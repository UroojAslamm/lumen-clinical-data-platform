"""Changes that must not change the answer, and one-step changes that must.

Failed checks print no patient ID, because each comparison is made before the assert.
"""

import csv
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pytest

from api.cohort import cohort
from pipeline.clean import clean
from pipeline.load import load_folder
from redteam.attacks import QUESTION
from redteam.sample import DATE_COLUMNS, FILES, renamed, rewrite, shifted

pytest_plugins = ["redteam.fixtures"]

DIABETES, PREDIABETES, HBA1C = "44054006", "15777000", "4548-4"
COMBINATION = "Glipizide 5 MG / metformin hydrochloride 500 MG Oral Tablet"
FOUR_YEARS = 4 * 365 + 1  # keeps every month and day, so ages stay exactly the same

Rows = dict[str, list[dict[str, str]]]


def load_clean(folder: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    load_folder(con, folder)
    clean(con, date.today())
    return con


def answer(folder: Path) -> set[str]:
    with load_clean(folder) as con:
        return cohort(con, QUESTION)


# --- Changes to the whole sample ---------------------------------------------------------------


@pytest.fixture(scope="module")
def expected(sample_folder) -> set[str]:
    patients = answer(sample_folder)
    assert patients, "The sample has no matching patient, so these tests would prove nothing."
    return patients


@pytest.mark.parametrize(
    "changes",
    [{"shuffle_seed": 7}, {"duplicate": 0.2}, {"shift_days": -FOUR_YEARS}],
    ids=["shuffled", "duplicated", "shifted"],
)
def test_answer_does_not_change(sample_folder, expected, changed_folder, changes):
    rewrite(sample_folder, changed_folder, **changes)
    same = answer(changed_folder) == expected
    assert same


def test_answer_follows_renamed_patients(sample_folder, expected, changed_folder):
    rewrite(sample_folder, changed_folder, rename_ids=True)
    same = answer(changed_folder) == {renamed(patient_id) for patient_id in expected}
    assert same


# --- Changes to the rows of one real matching patient ------------------------------------------


@pytest.fixture(scope="module")
def patient(sample_folder) -> Rows:
    """All rows of one matching patient, diagnosed less than 17 years before metformin.

    A later birth date then never removes the diagnosis, so it only changes the age.
    """
    with load_clean(sample_folder) as con:
        con.execute("CREATE TEMP TABLE matching (pid VARCHAR)")
        con.executemany("INSERT INTO matching VALUES (?)", [[p] for p in cohort(con, QUESTION)])
        found = con.execute(
            """
            SELECT pid FROM matching
            JOIN (SELECT pid, min(start_date) AS diagnosed FROM conditions
                  WHERE code = ? GROUP BY pid) USING (pid)
            JOIN (SELECT pid, min(start_date) AS treated FROM medications
                  WHERE list_contains(ingredients, 'metformin') GROUP BY pid) USING (pid)
            WHERE diagnosed > treated - INTERVAL 17 YEARS AND strftime(treated, '%m-%d') <> '02-29'
            ORDER BY pid LIMIT 1
            """,
            [DIABETES],
        ).fetchall()
    assert found, "The sample has no suitable matching patient."
    patient_id = found[0][0]
    return {file: _rows_of(sample_folder / f"{file}.csv", patient_id) for file in FILES}


def _rows_of(path: Path, patient_id: str) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as file:
        return [
            row for row in csv.DictReader(file) if patient_id in (row.get("Id"), row.get("PATIENT"))
        ]


@pytest.fixture
def matches(patient, changed_folder) -> Callable[..., bool]:
    """Apply a change to a copy of the patient's rows and ask the research question."""

    def check(change: Callable[[Rows], None]) -> bool:
        rows = {file: [dict(row) for row in patient[file]] for file in FILES}
        change(rows)
        for file in FILES:
            with (changed_folder / f"{file}.csv").open("w", encoding="utf-8", newline="") as target:
                writer = csv.DictWriter(target, fieldnames=list(rows[file][0]))
                writer.writeheader()
                writer.writerows(rows[file])
        return bool(answer(changed_folder))

    return check


def metformin(rows: Rows) -> list[dict[str, str]]:
    return [row for row in rows["medications"] if "metformin" in row["DESCRIPTION"].lower()]


def first_metformin(rows: Rows) -> date:
    return min(date.fromisoformat(row["START"][:10]) for row in metformin(rows))


def later_hba1c(rows: Rows) -> list[dict[str, str]]:
    first = first_metformin(rows).isoformat()
    return [
        row for row in rows["observations"] if row["CODE"] == HBA1C and row["DATE"][:10] > first
    ]


def years_before(day: date, years: int) -> date:
    return day.replace(year=day.year - years)


def test_the_unchanged_patient_matches(matches):
    assert matches(lambda rows: None)


@pytest.mark.parametrize(("value", "expected"), [("5.7", False), ("5.71", True)])
def test_hba1c_must_be_above_the_limit(matches, value, expected):
    def change(rows):
        for row in later_hba1c(rows):
            row["VALUE"] = value

    assert matches(change) is expected


@pytest.mark.parametrize(("days_later", "expected"), [(0, False), (1, True)])
def test_hba1c_must_be_on_a_later_day(matches, days_later, expected):
    def change(rows):
        day = first_metformin(rows) + timedelta(days=days_later)
        for row in later_hba1c(rows):
            row["DATE"] = day.isoformat() + row["DATE"][10:]

    assert matches(change) is expected


@pytest.mark.parametrize(("days_too_young", "expected"), [(0, True), (1, False)])
def test_patient_must_be_18_at_first_metformin(matches, days_too_young, expected):
    def change(rows):
        birth = years_before(first_metformin(rows), 18) + timedelta(days=days_too_young)
        rows["patients"][0]["BIRTHDATE"] = birth.isoformat()

    assert matches(change) is expected


@pytest.mark.parametrize(
    ("first_day", "expected"), [(date(2014, 2, 28), False), (date(2014, 3, 1), True)]
)
def test_leap_day_birthday_falls_on_1_march(matches, first_day, expected):
    """Born on 29 February 1996. Every event moves so that metformin starts on first_day."""

    def change(rows):
        days = (first_day - first_metformin(rows)).days
        for file in FILES:
            for row in rows[file]:
                for column in DATE_COLUMNS & row.keys():
                    row[column] = shifted(row[column], days)
        rows["patients"][0]["BIRTHDATE"] = "1996-02-29"

    assert matches(change) is expected


def test_prediabetes_is_not_diabetes(matches):
    def change(rows):
        for row in rows["conditions"]:
            row["CODE"] = row["CODE"].replace(DIABETES, PREDIABETES)

    assert not matches(change)


def test_metformin_counts_inside_a_combination(matches):
    def change(rows):
        for row in metformin(rows):
            row["DESCRIPTION"] = COMBINATION

    assert matches(change)
