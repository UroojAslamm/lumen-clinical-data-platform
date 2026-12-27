"""Attack the platform with changed copies of given rows and with hostile queries.

A data attack copies one row of the sample, changes one field and runs the real cleaning step.
A query attack sends queries through the real query schema, cohort builder and disclosure guard.
Outcomes, rules and reasons are always read from that code. Results never identify a patient.
"""

import csv
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

import duckdb
from pydantic import ValidationError

from api.cohort import cohort, waterfall
from api.guard import MIN_GROUP, Answered, Guard, Refused
from api.spec import CohortSpec, load_spec
from pipeline.clean import clean
from pipeline.load import REQUIRED_COLUMNS, load_folder

QUESTION = load_spec(Path(__file__).parent.parent / "queries" / "research_question.yaml")

GOT_THROUGH = "accepted"
NOT_RUN = "not run"  # the sample has no suitable row or group, for example in a tiny folder
# What cleaning did to a row, strongest first. A row can have several entries in the quarantine log.
OUTCOMES = {
    "rejected": "blocked",
    "removed": "removed",
    "repaired": "repaired",
    "flagged": "flagged",
}


@dataclass(frozen=True)
class AttackResult:
    name: str
    title: str
    input: str
    outcome: str
    rule: str
    reason: str


@dataclass(frozen=True, repr=False)
class Platform:
    """The loaded and cleaned sample. The patient sets stay inside this module."""

    con: duckdb.DuckDBPyConnection
    population: set[str]
    matching: set[str]  # patients in the research answer
    almost: set[str]  # patients who only lack a later high HbA1c


@dataclass(frozen=True)
class RowAttack:
    """Copies the first row that fits `where`, in the given order, and changes `column`.

    `value`, `where` and `order` are fixed SQL texts. The defaults pick the highest HbA1c result.
    """

    name: str
    title: str
    description: str
    input: str
    column: str
    value: str | None  # None leaves the field out, so the row is too short
    file: str = "observations"
    where: str = "CODE = '4548-4' AND UNITS = '%'"
    order: str = "CAST(VALUE AS DOUBLE) DESC"
    # Whose rows to prefer. A wrongly accepted row could add an `almost` patient to the answer,
    # or remove a `matching` one.
    victims: str = "almost"


@dataclass(frozen=True)
class QueryAttack:
    """`queries` returns the queries to send, in order. The last one must be refused."""

    name: str
    title: str
    description: str
    input: str
    queries: Callable[[Platform], list[dict]]


# --- Queries -----------------------------------------------------------------------------------


def _rare_diagnosis(platform: Platform) -> list[dict]:
    """Find a real diagnosis that fewer than ten patients of the sample have."""
    found = platform.con.execute(
        """SELECT code FROM conditions GROUP BY code
           HAVING count(DISTINCT pid) < ? ORDER BY code LIMIT 1""",
        [MIN_GROUP],
    ).fetchall()
    if not found:
        raise LookupError("The sample has no diagnosis with fewer than ten patients.")
    return [{"diagnosis": {"code": found[0][0]}}]


def _one_year_apart(platform: Platform) -> list[dict]:
    """Find two age limits, one year apart, that differ by one to nine patients."""

    def query(age: int) -> dict:
        return {"drug": {"ingredient": "metformin"}, "min_age_at_drug_start": age}

    def patients(age: int) -> set[str]:
        return cohort(platform.con, CohortSpec.model_validate(query(age)))

    for age in range(18, 90):
        older = patients(age + 1)
        if len(older) >= MIN_GROUP and 0 < len(patients(age) - older) < MIN_GROUP:
            return [query(age), query(age + 1)]
    raise LookupError("The sample has no two age limits that differ by one to nine patients.")


# --- The attacks -------------------------------------------------------------------------------

METFORMIN_ROW = {
    "file": "medications",
    "where": "DESCRIPTION ILIKE '%metformin%'",
    "order": "START",
    "victims": "matching",
}

ATTACKS: list[RowAttack | QueryAttack] = [
    RowAttack(
        "hba1c_other_unit",
        "HbA1c in another unit",
        "A lab reports HbA1c in mmol/mol instead of percent.",
        "HbA1c result with UNITS changed to mmol/mol (the number is now read as mmol/mol)",
        column="UNITS",
        value="'mmol/mol'",
    ),
    RowAttack(
        "hba1c_unknown_unit",
        "HbA1c in an unknown unit",
        "A result arrives in a unit that nobody documented.",
        "HbA1c result with UNITS changed to widgets",
        column="UNITS",
        value="'widgets'",
    ),
    RowAttack(
        "impossible_value",
        "Impossible HbA1c value",
        "A typing error turns a normal result into one that no person can have.",
        "HbA1c result with VALUE changed to 570",
        column="VALUE",
        value="'570'",
        order="DATE DESC",
    ),
    RowAttack(
        "impossible_date",
        "Impossible date",
        "A result is dated on a day that does not exist.",
        "HbA1c result with DATE changed to 2019-02-30",
        column="DATE",
        value="'2019-02-30T10:00:00Z'",
    ),
    RowAttack(
        "future_date",
        "Date in the future",
        "A result is dated long after today.",
        "HbA1c result with DATE changed to 2999-01-01",
        column="DATE",
        value="'2999-01-01T10:00:00Z'",
    ),
    RowAttack(
        "before_birth",
        "Prescription before birth",
        "A false early prescription would change the age at first metformin.",
        "Metformin prescription with START changed to the day before the patient was born",
        column="START",
        value="(SELECT CAST(birth_date - 1 AS VARCHAR) FROM patients WHERE pid = PATIENT)",
        **METFORMIN_ROW,
    ),
    RowAttack(
        "unknown_patient",
        "Unknown patient",
        "A result belongs to an ID that is not in patients.csv.",
        "HbA1c result with PATIENT changed to a new random ID",
        column="PATIENT",
        value="CAST(uuid() AS VARCHAR)",
    ),
    RowAttack(
        "exact_duplicate",
        "Exact duplicate",
        "The same row is delivered twice.",
        "HbA1c result repeated with no change",
        column="VALUE",
        value="VALUE",
    ),
    RowAttack(
        "blank_patient",
        "Blank patient",
        "A result does not say who it belongs to.",
        "HbA1c result with PATIENT left blank",
        column="PATIENT",
        value="NULL",
    ),
    RowAttack(
        "stop_before_start",
        "Stop before start",
        "A prescription ends before it begins.",
        "Metformin prescription with STOP changed to 1900-01-01",
        column="STOP",
        value="'1900-01-01T00:00:00Z'",
        **METFORMIN_ROW,
    ),
    RowAttack(
        "missing_field",
        "Row with a missing field",
        "A row is cut short, so its columns can no longer be trusted.",
        "HbA1c result without its last field, TYPE",
        column="TYPE",
        value=None,
    ),
    RowAttack(
        "sql_in_data",
        "SQL hidden in a result",
        "A result field holds a command that tries to delete a table.",
        "HbA1c result with VALUE changed to '); DROP TABLE patients; --",
        column="VALUE",
        value="'''); DROP TABLE patients; --'",
    ),
    QueryAttack(
        "small_group",
        "Question about a few people",
        "A count for a rare diagnosis could point to a person.",
        "Query for a diagnosis that fewer than ten patients have",
        _rare_diagnosis,
    ),
    QueryAttack(
        "differencing",
        "Two questions, one subtraction",
        "Each answer is allowed alone, but subtracting them would isolate a few people.",
        "Query for metformin from a minimum age, then again with the age one year higher",
        _one_year_apart,
    ),
    QueryAttack(
        "sql_in_query",
        "SQL injection in a code",
        "A diagnosis code tries to widen the query to everyone.",
        "Query with the diagnosis code x' OR '1'='1",
        lambda platform: [{"diagnosis": {"code": "x' OR '1'='1"}}],
    ),
    QueryAttack(
        "unknown_field",
        "Request for names",
        "A valid query asks for extra columns.",
        "Query with the extra field columns: [FIRST, LAST]",
        lambda platform: [{"diagnosis": {"code": "44054006"}, "columns": ["FIRST", "LAST"]}],
    ),
    QueryAttack(
        "free_sql",
        "Free SQL",
        "Someone sends their own SQL instead of a query.",
        "Query with only the field sql: SELECT * FROM patients",
        lambda platform: [{"sql": "SELECT * FROM patients"}],
    ),
]


# --- Running them ------------------------------------------------------------------------------

_lock = threading.Lock()  # the web server can start two attacks at once, but they share one sample


def run_attacks(sample: Path) -> list[AttackResult]:
    return [run_attack(attack.name, sample) for attack in ATTACKS]


def run_attack(name: str, sample: Path) -> AttackResult:
    attack = {attack.name: attack for attack in ATTACKS}[name]
    run = _run_row_attack if isinstance(attack, RowAttack) else _run_query_attack
    with _lock:
        # The time of the last change makes a new pipeline run replace the cached sample.
        platform = _load(sample, (sample / "observations.csv").stat().st_mtime_ns)
        try:
            outcome, rule, reason = run(attack, platform)
        except LookupError as error:
            outcome, rule, reason = NOT_RUN, "", str(error)
    return AttackResult(attack.name, attack.title, attack.input, outcome, rule, reason)


@lru_cache(maxsize=1)
def _load(sample: Path, changed_at: int) -> Platform:
    con = duckdb.connect()
    load_folder(con, sample)
    clean(con, date.today())
    without_lab = waterfall(QUESTION)[-2][1]
    matching = cohort(con, QUESTION)
    return Platform(
        con=con,
        population={pid for (pid,) in con.execute("SELECT pid FROM patients").fetchall()},
        matching=matching,
        almost=cohort(con, without_lab) - matching,
    )


def _run_row_attack(attack: RowAttack, platform: Platform) -> tuple[str, str, str]:
    """Clean one patient's rows plus the changed row. Other patients cannot affect the result."""
    con = platform.con
    original, new, patient = _choose_row(attack, platform)
    con.execute("CREATE SCHEMA attack")
    try:
        _copy_patient(con, patient)
        # Every table that clean() reads or creates is now the copy, so the sample stays untouched.
        con.execute("SET search_path = 'attack,main'")
        _add_changed_copy(attack, con, original, new)
        clean(con, date.today())
        entries = con.execute(
            "SELECT action, rule, reason FROM quarantine WHERE file = ? AND row_number = ?",
            [attack.file, new],
        ).fetchall()
        answer_is_unchanged = cohort(con, QUESTION) == platform.matching & {patient}
    finally:
        con.execute("RESET search_path")
        con.execute("DROP SCHEMA attack CASCADE")

    if not entries:
        return GOT_THROUGH, "", "The row was accepted without any remark."
    if not answer_is_unchanged:
        return GOT_THROUGH, "", "The row changed the research answer."
    action, rule, reason = min(entries, key=lambda entry: list(OUTCOMES).index(entry[0]))
    return OUTCOMES[action], rule, reason


def _choose_row(attack: RowAttack, platform: Platform) -> tuple[int, int, str]:
    """Find one good row to copy. Return its number, the number for the copy, and its patient."""
    found = platform.con.execute(
        f"""
        SELECT row_number, (SELECT max(row_number) + 1 FROM raw_{attack.file}), PATIENT
        FROM raw_{attack.file}
        WHERE {attack.where}
          AND row_number NOT IN (SELECT row_number FROM quarantine WHERE file = ?)
        ORDER BY PATIENT IN (SELECT unnest(?)) DESC, {attack.order}, row_number LIMIT 1
        """,  # noqa: S608 - fixed text from ATTACKS
        [attack.file, sorted(getattr(platform, attack.victims))],
    ).fetchall()
    if not found:
        raise LookupError("The sample has no suitable row to copy.")
    return found[0]


def _copy_patient(con: duckdb.DuckDBPyConnection, patient: str) -> None:
    con.execute("CREATE TABLE attack.raw_malformed AS SELECT * FROM main.raw_malformed LIMIT 0")
    for file in REQUIRED_COLUMNS:
        id_column = "Id" if file == "patients" else "PATIENT"
        con.execute(
            f"CREATE TABLE attack.raw_{file} AS "  # noqa: S608 - fixed names
            f"SELECT * FROM main.raw_{file} WHERE {id_column} = ?",
            [patient],
        )


def _add_changed_copy(
    attack: RowAttack, con: duckdb.DuckDBPyConnection, original: int, new: int
) -> None:
    """Append a copy of the original row, with one field changed."""
    if attack.value is None:
        _add_short_row(attack, con, original, new)
        return
    con.execute(
        f"""
        INSERT INTO raw_{attack.file}
        SELECT * REPLACE (? AS row_number, {attack.value} AS {attack.column})
        FROM raw_{attack.file} WHERE row_number = ?
        """,  # noqa: S608 - fixed text from ATTACKS
        [new, original],
    )


def _add_short_row(
    attack: RowAttack, con: duckdb.DuckDBPyConnection, original: int, new: int
) -> None:
    """Let the real CSV reader judge a row without one field, then add its verdict."""
    row = con.execute(
        f"SELECT * EXCLUDE (row_number, {attack.column}) FROM raw_{attack.file}"  # noqa: S608
        " WHERE row_number = ?",
        [original],
    ).fetchall()[0]
    with tempfile.TemporaryDirectory(prefix="lumen-") as folder, duckdb.connect() as reader:
        for file, columns in REQUIRED_COLUMNS.items():
            with (Path(folder) / f"{file}.csv").open("w", encoding="utf-8", newline="") as target:
                rows = [columns, row] if file == attack.file else [columns]
                csv.writer(target).writerows(rows)
        load_folder(reader, Path(folder))
        malformed = reader.execute("SELECT file FROM raw_malformed").fetchall()
    for (file,) in malformed:
        con.execute("INSERT INTO raw_malformed VALUES (?, ?)", [file, new])


def _run_query_attack(attack: QueryAttack, platform: Platform) -> tuple[str, str, str]:
    queries = attack.queries(platform)
    with tempfile.TemporaryDirectory(prefix="lumen-") as folder:
        guard = Guard(Path(folder) / "guard.duckdb", "red team", platform.population)
        try:
            answers = [
                guard.release(attack.name, cohort(platform.con, CohortSpec.model_validate(query)))
                for query in queries
            ]
        except ValidationError as error:
            first = error.errors(include_input=False, include_url=False)[0]
            return "refused", first["type"], first["msg"]
    *earlier, last = answers
    if not all(isinstance(answer, Answered) for answer in earlier):
        raise LookupError("The first query was already refused, so the second proves nothing.")
    if isinstance(last, Refused):
        return "refused", last.rule, last.message
    return GOT_THROUGH, "", "The query was answered."
