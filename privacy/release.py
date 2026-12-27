"""Builds the release database: the same tables as staging, without identities or real dates.

The release is always a new file that receives selected columns. Copying the staging file and
deleting the identifiers would be unsafe, because deleted values can stay in unused pages.
"""

from datetime import date
from pathlib import Path
from typing import NamedTuple

import duckdb

from privacy.pseudonym import MAX_SHIFT_DAYS, pseudonym, shift_days

TABLES = ("patients", "conditions", "medications", "observations", "quarantine")

# Every dated record in one shape. It works on staging and on the release, because both use the
# same names. Birth dates are left out: the release hides some of them on purpose.
TIMELINE_VIEW = """
CREATE OR REPLACE TEMP VIEW timeline AS
    SELECT pid, 'death' AS kind, NULL AS code, death_date AS day, NULL::DATE AS stop_day
    FROM patients
    UNION ALL
    SELECT pid, 'condition', code, start_date, stop_date FROM conditions
    UNION ALL
    SELECT pid, 'medication', code, start_date, stop_date FROM medications
    UNION ALL
    SELECT pid, 'observation', code, obs_date, NULL FROM observations
"""

# The only link between original IDs and pseudonyms. It is a temporary table of the staging
# connection and is dropped after the build.
#
# reaches_90 is true for a patient who is 90 or over at the last known moment: death or the last
# date in the records, or, for the living, the latest event of the whole dataset. Adding 90 years
# to 29 February gives 28 February, so in doubt the birth date is hidden a day early.
PATIENT_MAP = """
CREATE OR REPLACE TEMP TABLE patient_map AS
WITH derived AS (
    SELECT unnest($pids) AS pid, unnest($pseudonyms) AS pseudonym, unnest($shifts)::INTEGER AS shift
),
last_days AS (
    SELECT pid, max(greatest(day, stop_day)) AS last_day FROM timeline GROUP BY pid
)
SELECT
    pid,
    pseudonym,
    shift,
    CASE
        WHEN death_date IS NULL THEN greatest(last_day, (SELECT max(day) FROM timeline))
        ELSE last_day
    END >= birth_date + INTERVAL 90 YEAR AS reaches_90
FROM patients JOIN derived USING (pid) JOIN last_days USING (pid)
"""

# Rows are sorted by pseudonym, so their order says nothing about the order in the source files.
# least(age, 90) would turn a missing age into 90, hence the CASE.
RELEASE_TABLES = (
    """
    CREATE TABLE lumen_release.patients (
        pid VARCHAR, birth_date DATE, death_date DATE,
        gender VARCHAR, race VARCHAR, ethnicity VARCHAR, marital VARCHAR
    )
    """,
    """
    INSERT INTO lumen_release.patients
    SELECT
        pseudonym, CASE WHEN reaches_90 THEN NULL ELSE birth_date - shift END, death_date - shift,
        gender, race, ethnicity, marital
    FROM patients JOIN patient_map USING (pid)
    ORDER BY ALL
    """,
    """
    CREATE TABLE lumen_release.conditions (
        pid VARCHAR, start_date DATE, stop_date DATE,
        code VARCHAR, description VARCHAR, age INTEGER
    )
    """,
    """
    INSERT INTO lumen_release.conditions
    SELECT
        pseudonym, start_date - shift, stop_date - shift,
        code, description, CASE WHEN age > 90 THEN 90 ELSE age END
    FROM conditions JOIN patient_map USING (pid)
    ORDER BY ALL
    """,
    """
    CREATE TABLE lumen_release.medications (
        pid VARCHAR, start_date DATE, stop_date DATE,
        code VARCHAR, description VARCHAR, ingredients VARCHAR[], age INTEGER
    )
    """,
    """
    INSERT INTO lumen_release.medications
    SELECT
        pseudonym, start_date - shift, stop_date - shift,
        code, description, ingredients, CASE WHEN age > 90 THEN 90 ELSE age END
    FROM medications JOIN patient_map USING (pid)
    ORDER BY ALL
    """,
    """
    CREATE TABLE lumen_release.observations (
        pid VARCHAR, obs_date DATE, code VARCHAR, description VARCHAR,
        value_num DECIMAL(18, 6), value_text VARCHAR, unit VARCHAR, age INTEGER
    )
    """,
    """
    INSERT INTO lumen_release.observations
    SELECT
        pseudonym, obs_date - shift, code, description,
        value_num, value_text, unit, CASE WHEN age > 90 THEN 90 ELSE age END
    FROM observations JOIN patient_map USING (pid)
    ORDER BY ALL
    """,
    """
    CREATE TABLE lumen_release.quarantine (
        file VARCHAR, row_number BIGINT, rule VARCHAR, action VARCHAR, reason VARCHAR
    )
    """,
    """
    INSERT INTO lumen_release.quarantine
    SELECT file, row_number, rule, action, reason FROM quarantine
    """,
)

# One line per patient. The fingerprint covers every date as a distance from the patient's first
# day, so it stays the same only if all dates of the patient moved by the same number of days.
PATIENT_SUMMARY = """
WITH first_days AS (SELECT pid, min(day) AS first_day FROM timeline GROUP BY pid)
SELECT
    pid,
    any_value(birth_date),
    any_value(first_day),
    count(*),
    sum(hash(kind, code, day - first_day, stop_day - first_day))
FROM timeline JOIN first_days USING (pid) JOIN patients USING (pid)
GROUP BY pid
"""

UNKNOWN_PATIENTS = "SELECT count(*) FROM timeline WHERE pid NOT IN (SELECT pid FROM patients)"

VISIBLE_BIRTH_DATE_AT_90 = """
SELECT count(*) FROM patients
WHERE birth_date IS NOT NULL AND pid IN (
    SELECT pid FROM conditions WHERE age >= 90
    UNION ALL SELECT pid FROM medications WHERE age >= 90
    UNION ALL SELECT pid FROM observations WHERE age >= 90
)
"""


class ReleaseError(Exception):
    """The release failed its self-check. The message never names a patient."""


class Summary(NamedTuple):
    birth_date: date | None
    first_day: date | None
    records: int
    fingerprint: int


def build_release(staging_con: duckdb.DuckDBPyConnection, release_path: Path, key: bytes) -> None:
    """Write the release file. If anything fails, no release file is left behind."""
    release_path = Path(release_path)
    release_path.parent.mkdir(parents=True, exist_ok=True)
    unfinished = release_path.with_name(release_path.name + ".unfinished")
    _delete_database(release_path)
    _delete_database(unfinished)
    try:
        _write(staging_con, unfinished, key)
        _self_check(staging_con, unfinished, key)
        unfinished.replace(release_path)
    finally:
        staging_con.execute("DROP TABLE IF EXISTS temp.patient_map")
        staging_con.execute("DROP VIEW IF EXISTS temp.timeline")
        _delete_database(unfinished)


def _write(con: duckdb.DuckDBPyConnection, path: Path, key: bytes) -> None:
    pids = [pid for (pid,) in con.execute("SELECT pid FROM patients").fetchall()]
    con.execute(TIMELINE_VIEW)
    con.execute(
        PATIENT_MAP,
        {
            "pids": pids,
            "pseudonyms": [pseudonym(key, pid) for pid in pids],
            "shifts": [shift_days(key, pid) for pid in pids],
        },
    )
    quoted_path = str(path).replace("'", "''")
    con.execute(f"ATTACH '{quoted_path}' AS lumen_release")
    try:
        for statement in RELEASE_TABLES:
            con.execute(statement)
        con.execute("CHECKPOINT lumen_release")
    finally:
        con.execute("DETACH lumen_release")


def _self_check(staging_con: duckdb.DuckDBPyConnection, path: Path, key: bytes) -> None:
    """Compare the finished file with staging. It is opened again, to test what was written."""
    with duckdb.connect(str(path), read_only=True) as release_con:
        release_con.execute(TIMELINE_VIEW)
        for table in TABLES:
            if _count_rows(staging_con, table) != _count_rows(release_con, table):
                raise ReleaseError(f"The number of rows in '{table}' changed.")
        if _number(release_con, UNKNOWN_PATIENTS):
            raise ReleaseError("Some records belong to no patient in the release.")
        if _number(release_con, VISIBLE_BIRTH_DATE_AT_90):
            raise ReleaseError("A birth date is visible for a patient of 90 or over.")
        original = _summaries(staging_con)
        released = _summaries(release_con)

    if released.keys() != {pseudonym(key, pid) for pid in original}:
        raise ReleaseError("The release does not hold the same patients as staging.")
    for pid, before in original.items():
        _check_dates(before, released[pseudonym(key, pid)])


def _check_dates(before: Summary, after: Summary) -> None:
    if (before.records, before.fingerprint) != (after.records, after.fingerprint):
        raise ReleaseError("The days between the events of a patient changed.")
    offsets = {
        (real - shifted).days
        for real, shifted in (
            (before.birth_date, after.birth_date),
            (before.first_day, after.first_day),
        )
        if real and shifted
    }
    if len(offsets) > 1:
        raise ReleaseError("The birth date and the events of a patient moved differently.")
    if any(not 1 <= offset <= MAX_SHIFT_DAYS for offset in offsets):
        raise ReleaseError("A date did not move back by 1 to 730 days.")


def _summaries(con: duckdb.DuckDBPyConnection) -> dict[str, Summary]:
    return {pid: Summary(*rest) for pid, *rest in con.execute(PATIENT_SUMMARY).fetchall()}


def _count_rows(con: duckdb.DuckDBPyConnection, table: str) -> int:
    return _number(con, f"SELECT count(*) FROM {table}")  # noqa: S608 - names come from TABLES


def _number(con: duckdb.DuckDBPyConnection, sql: str) -> int:
    return con.execute(sql).fetchall()[0][0]


def _delete_database(path: Path) -> None:
    path.unlink(missing_ok=True)
    path.with_name(path.name + ".wal").unlink(missing_ok=True)
