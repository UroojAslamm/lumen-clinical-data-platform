"""Cleaning rules, checked with a few minimal rows per test. These rows are not a dataset."""

import csv
from datetime import date
from decimal import Decimal

import duckdb
import pytest

from pipeline.clean import clean
from pipeline.load import REQUIRED_COLUMNS, load_folder
from pipeline.rules import RULES

TODAY = date(2021, 12, 31)
METFORMIN = "Metformin 500 MG Oral Tablet"
MARKER = "zzmarkerzz"

# A valid row for each file. A test only writes the fields that matter to it.
EVENT = {"PATIENT": "p1", "START": "2020-01-01", "CODE": "c1", "DESCRIPTION": "d"}
LAB = {"PATIENT": "p1", "DATE": "2020-01-01", "CODE": "4548-4", "VALUE": "5.7", "UNITS": "%"}
VALID = {
    "patients": {"Id": "p1", "BIRTHDATE": "1970-06-15"},
    "conditions": EVENT,
    "medications": EVENT | {"DESCRIPTION": METFORMIN},
    "observations": LAB | {"DESCRIPTION": "d", "TYPE": "numeric"},
}

# Every rule at least once. The number is the row number, and a list is written as it is.
EVERY_RULE = {
    "patients": [
        {"DEATHDATE": "2021-06-01"},  # 1 kept
        {"DEATHDATE": "2021-06-01"},  # 2 exact_duplicate
        ["p3", "too short"],  # 3 malformed_row
        {"Id": ""},  # 4 missing_required
        {"Id": "p5", "BIRTHDATE": "1970-02-30"},  # 5 bad_date
        {"Id": "p6", "BIRTHDATE": "2022-01-01"},  # 6 future_date
        {"DEATHDATE": "2021-06-02"},  # 7 conflicting_patient
        {"Id": "p8", "DEATHDATE": "1960-01-01"},  # 8 bad_death_date
    ],
    "conditions": [
        {},  # 1 same_key_different_value, with row 9
        {"PATIENT": "nobody"},  # 2 unknown_patient
        {"PATIENT": "p5"},  # 3 patient_rejected
        {"START": "1960-01-01"},  # 4 before_birth
        {"START": "2021-07-01"},  # 5 after_death
        {"CODE": "c6", "STOP": "soon"},  # 6 bad_stop_date
        {"CODE": "c7", "STOP": "2019-12-31"},  # 7 stop_before_start
        {"CODE": "c8", "STOP": "2022-06-01"},  # 8 future_stop
        {"DESCRIPTION": "other"},  # 9 same_key_different_value, with row 1
        {"PATIENT": "nobody"},  # 10 exact_duplicate
    ],
    "medications": [
        {},  # 1 kept
        {"CODE": "c2", "DESCRIPTION": "Zzbrand 28 Day Pack"},  # 2 no_generic_name
        {"START": ""},  # 3 missing_required
        ["too short"],  # 4 malformed_row
    ],
    "observations": [
        {"DESCRIPTION": "1"},  # 1 kept
        {"DESCRIPTION": "2", "VALUE": "x" * 1001},  # 2 signal_payload
        {"DESCRIPTION": "3", "VALUE": ""},  # 3 blank_value
        {"DESCRIPTION": "4", "VALUE": "high"},  # 4 not_a_number
        {"DESCRIPTION": "5", "UNITS": "mg"},  # 5 unknown_unit
        {"DESCRIPTION": "6", "CODE": "x-1"},  # 6 unit_not_in_table
        {"DESCRIPTION": "7", "VALUE": "50", "UNITS": "mmol/mol"},  # 7 unit_converted
        {"DESCRIPTION": "8", "CODE": "1742-6", "UNITS": "[iU]/L"},  # 8 unit_spelling
        {
            "DESCRIPTION": "9",
            "CODE": "2885-2",
            "VALUE": "70",
            "UNITS": "g/dL",
        },  # 9 unit_mislabelled
        {"DESCRIPTION": "10", "VALUE": "26"},  # 10 impossible_value
        {"DESCRIPTION": "11", "VALUE": "21"},  # 11 unusual_value
        {"DESCRIPTION": "12", "CODE": "QALY"},  # 12 withheld_result
    ],
}


def load_rows(folder, **files):
    """Write the rows as four CSV files, then load and clean them. Return (con, records_read)."""
    for name, columns in REQUIRED_COLUMNS.items():
        rows = files.get(name, [])
        extra = {key for row in rows if isinstance(row, dict) for key in row} - set(columns)
        header = [*columns, *sorted(extra)]
        with (folder / f"{name}.csv").open("w", encoding="utf-8", newline="") as target:
            writer = csv.writer(target)
            writer.writerow(header)
            for row in rows:
                if isinstance(row, dict):
                    row = VALID[name] | row
                    row = [row.get(column, "") for column in header]
                writer.writerow(row)
    con = duckdb.connect(config={"threads": 1})
    records = load_folder(con, folder)
    clean(con, today=TODAY)
    return con, records


def run(folder, **files):
    """Clean the rows. Without patient rows, p1 exists and was born on 1970-06-15."""
    return load_rows(folder, **({"patients": [{}]} | files))[0]


def log(con):
    return con.execute(
        "SELECT file, row_number, rule, action FROM quarantine ORDER BY file, row_number, rule"
    ).fetchall()


def rules(con, file):
    """The logged rules of one file as (row_number, rule)."""
    return [(number, rule) for name, number, rule, _ in log(con) if name == file]


def rows(con, columns, table):
    return con.execute(f"SELECT {columns} FROM {table} ORDER BY ALL").fetchall()


def labs(folder, *cases):
    """Clean one result per (code, value, unit). Return one tuple per case, in order.

    A kept result is (number or text, unit, *rules). A result that is left out is (*rules,).
    """
    con = run(
        folder,
        observations=[
            {"CODE": code, "VALUE": value, "UNITS": unit, "DESCRIPTION": f"case {number}"}
            for number, (code, value, unit) in enumerate(cases, start=1)
        ],
    )
    found = []
    for number in range(1, len(cases) + 1):
        kept = con.execute(
            "SELECT value_num, value_text, unit FROM observations WHERE description = ?",
            [f"case {number}"],
        ).fetchall()
        broken = [rule for row_number, rule in rules(con, "observations") if row_number == number]
        for value_num, value_text, unit in kept:
            assert value_num is None or value_text is None
            broken = [value_text if value_num is None else value_num, unit, *broken]
        found.append(tuple(broken))
    return found


def a1c(folder, *values, unit="%"):
    return labs(folder, *[("4548-4", value, unit) for value in values])


# --- Every rule -----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def every_rule(tmp_path_factory):
    return run(tmp_path_factory.mktemp("every_rule"), **EVERY_RULE)


def test_every_rule_is_logged_with_its_row_and_action(every_rule):
    assert log(every_rule) == [
        ("conditions", 1, "same_key_different_value", "flagged"),
        ("conditions", 2, "unknown_patient", "rejected"),
        ("conditions", 3, "patient_rejected", "rejected"),
        ("conditions", 4, "before_birth", "rejected"),
        ("conditions", 5, "after_death", "flagged"),
        ("conditions", 6, "bad_stop_date", "repaired"),
        ("conditions", 7, "stop_before_start", "repaired"),
        ("conditions", 8, "future_stop", "flagged"),
        ("conditions", 9, "same_key_different_value", "flagged"),
        ("conditions", 10, "exact_duplicate", "removed"),
        ("medications", 2, "no_generic_name", "flagged"),
        ("medications", 3, "missing_required", "rejected"),
        ("medications", 4, "malformed_row", "rejected"),
        ("observations", 2, "signal_payload", "removed"),
        ("observations", 3, "blank_value", "flagged"),
        ("observations", 4, "not_a_number", "flagged"),
        ("observations", 5, "unknown_unit", "rejected"),
        ("observations", 6, "unit_not_in_table", "flagged"),
        ("observations", 7, "unit_converted", "repaired"),
        ("observations", 8, "unit_spelling", "repaired"),
        ("observations", 9, "unit_mislabelled", "repaired"),
        ("observations", 10, "impossible_value", "rejected"),
        ("observations", 11, "unusual_value", "flagged"),
        ("observations", 12, "withheld_result", "removed"),
        ("patients", 2, "exact_duplicate", "removed"),
        ("patients", 3, "malformed_row", "rejected"),
        ("patients", 4, "missing_required", "rejected"),
        ("patients", 5, "bad_date", "rejected"),
        ("patients", 6, "future_date", "rejected"),
        ("patients", 7, "conflicting_patient", "rejected"),
        ("patients", 8, "bad_death_date", "repaired"),
    ]


def test_no_rule_is_left_untested(every_rule):
    """Fails when a rule is added to RULES without a row in EVERY_RULE that triggers it."""
    assert {rule for _, _, rule, _ in log(every_rule)} == set(RULES)


def test_reasons_never_contain_a_value_from_the_row(tmp_path):
    parsed = {"BIRTHDATE", "DEATHDATE", "START", "STOP", "DATE", "CODE", "VALUE", "UNITS", "TYPE"}
    files = {}
    for name, columns in REQUIRED_COLUMNS.items():
        # The rows of EVERY_RULE with the marker in each field that does not decide the rule...
        full = [VALID[name] | row for row in EVERY_RULE[name] if isinstance(row, dict)]
        files[name] = [
            {c: row.get(c, "") if c in parsed else f"{row.get(c, '')} {MARKER}" for c in columns}
            for row in full
        ]
        # ...and rows with the marker in the other fields too: all, all but the parent, too few.
        day = {"patients": "BIRTHDATE", "observations": "DATE"}.get(name, "START")
        everywhere = dict.fromkeys(columns, MARKER)
        parent = {"PATIENT": f"p1 {MARKER}"} if name != "patients" else {}
        files[name] += [everywhere, everywhere | parent | {day: "2020-01-01"}, [MARKER]]

    con = run(tmp_path, **files)
    logged = con.execute("SELECT DISTINCT rule, action, reason FROM quarantine").fetchall()
    assert {rule for rule, _, _ in logged} == set(RULES)
    assert all(RULES[rule] == (action, reason) for rule, action, reason in logged)
    assert not [row for row in con.execute("FROM quarantine").fetchall() if MARKER in str(row)]
    assert MARKER in str(con.execute("FROM raw_observations").fetchall())


# --- Which rule wins ------------------------------------------------------------------------


def test_only_the_first_broken_rule_of_an_event_is_logged(tmp_path):
    several = [
        {"PATIENT": "nobody", "DATE": "x", "VALUE": "99"},
        {"PATIENT": "nobody", "DATE": "x", "VALUE": "99"},
        {"PATIENT": "nobody", "CODE": ""},
        {"PATIENT": "p2", "DATE": "x"},
        {"DATE": "x", "VALUE": "99"},
        {"DATE": "2022-01-01", "VALUE": "99"},
        {"DATE": "1960-01-01", "VALUE": "x" * 1001},
        {"VALUE": "99", "UNITS": "mg"},
    ]
    con = run(tmp_path, patients=[{}, {"Id": "p2", "BIRTHDATE": "x"}], observations=several)
    assert rules(con, "observations") == [
        (1, "unknown_patient"),
        (2, "exact_duplicate"),
        (3, "missing_required"),
        (4, "patient_rejected"),
        (5, "bad_date"),
        (6, "future_date"),
        (7, "before_birth"),
        (8, "unknown_unit"),
    ]


def test_only_the_first_broken_rule_of_a_patient_is_logged(tmp_path):
    bad = {"BIRTHDATE": "x", "DEATHDATE": "x"}
    con = run(tmp_path, patients=[{}, bad, bad, bad | {"Id": " "}])
    assert rules(con, "patients") == [
        (2, "bad_date"),
        (3, "exact_duplicate"),
        (4, "missing_required"),
    ]


# --- Duplicates and repeated patients -------------------------------------------------------


def test_first_copy_is_kept_and_blanks_count_as_equal(tmp_path):
    con = run(tmp_path, conditions=[{"STOP": ""}, {"STOP": ""}, {"CODE": "c2"}, {"STOP": ""}])
    assert rows(con, "code, stop_date", "conditions") == [("c1", None), ("c2", None)]
    assert log(con) == [
        ("conditions", 2, "exact_duplicate", "removed"),
        ("conditions", 4, "exact_duplicate", "removed"),
    ]


def test_rows_that_differ_in_an_unused_column_are_not_duplicates(tmp_path):
    con = run(tmp_path, conditions=[{"ENCOUNTER": "e1"}, {"ENCOUNTER": "e2"}])
    assert len(rows(con, "code", "conditions")) == 2
    assert rules(con, "conditions") == [(n, "same_key_different_value") for n in (1, 2)]


def test_first_valid_row_of_a_repeated_patient_wins(tmp_path):
    con = run(
        tmp_path,
        patients=[
            {"BIRTHDATE": "1970-02-30"},
            {"BIRTHDATE": "1980-01-01"},
            {"BIRTHDATE": "1990-01-01"},
        ],
        conditions=[{}],
    )
    assert rows(con, "pid, birth_date", "patients") == [("p1", date(1980, 1, 1))]
    assert rules(con, "patients") == [(1, "bad_date"), (3, "conflicting_patient")]
    assert rows(con, "pid, age", "conditions") == [("p1", 40)]


def test_padded_patient_id_is_the_same_patient(tmp_path):
    con = run(tmp_path, patients=[{}, {"Id": " p1 "}], conditions=[{"PATIENT": " p1 "}])
    assert rules(con, "patients") == [(2, "conflicting_patient")]
    assert rows(con, "pid", "conditions") == [("p1",)]


def test_children_of_a_rejected_and_of_an_unknown_patient(tmp_path):
    children = [{"PATIENT": "p2"}, {"PATIENT": "nobody"}, {}]
    con = run(
        tmp_path,
        patients=[{}, {"Id": "p2", "BIRTHDATE": ""}],
        conditions=children,
        medications=children,
        observations=children,
    )
    for file in ("conditions", "medications", "observations"):
        assert rules(con, file) == [(1, "patient_rejected"), (2, "unknown_patient")]
        assert rows(con, "pid", file) == [("p1",)]


# --- Dates and age --------------------------------------------------------------------------


def test_age_is_in_completed_years(tmp_path):
    con = run(
        tmp_path,
        patients=[{}, {"Id": "leap", "BIRTHDATE": "2000-02-29"}],
        conditions=[
            {"START": "2020-06-14", "CODE": "a day before"},
            {"START": "2020-06-15", "CODE": "b birthday"},
            {"START": "2021-02-28", "CODE": "c not yet", "PATIENT": "leap"},
            {"START": "2021-03-01", "CODE": "d other year", "PATIENT": "leap"},
            {"START": "2020-02-29", "CODE": "e leap year", "PATIENT": "leap"},
            {"START": "1970-06-15", "CODE": "f day of birth"},
        ],
    )
    assert [age for _, age in rows(con, "code, age", "conditions")] == [49, 50, 20, 21, 20, 0]


def test_age_is_the_same_in_every_event_table(tmp_path):
    day = "2020-06-14"
    con = run(
        tmp_path,
        conditions=[{"START": day}],
        medications=[{"START": day}],
        observations=[{"DATE": day}],
    )
    assert rows(con, "age", "conditions") == [(49,)]
    assert rows(con, "age", "medications") == [(49,)]
    assert rows(con, "age", "observations") == [(49,)]


def test_timestamp_near_midnight_keeps_the_date_as_written(tmp_path):
    late, early = "2020-01-01T23:59:59Z", "2020-01-02T00:00:01Z"
    con = run(
        tmp_path,
        patients=[{"BIRTHDATE": late}],
        medications=[{"START": late, "STOP": early}],
        observations=[{"DATE": early}],
    )
    first, second = date(2020, 1, 1), date(2020, 1, 2)
    assert rows(con, "birth_date", "patients") == [(first,)]
    assert rows(con, "start_date, stop_date", "medications") == [(first, second)]
    assert rows(con, "obs_date", "observations") == [(second,)]


def test_odd_dates_are_rejected_without_a_crash(tmp_path):
    odd = """0000-00-00 2020-1-5 20200105 2020-01-01garbage 2020-02-30 2019-02-29 2020-13-01
        2020/01/01 01-01-2020 -2020-01-01 '2020-01-01' "2020-01-01" today infinity
        ٢٠٢٠-٠١-٠١ ２０２０-01-01 2020‑01‑01""".split()
    odd.append("2" * 100_000)
    con = run(tmp_path, conditions=[{"START": text} for text in odd])
    assert rules(con, "conditions") == [(n, "bad_date") for n in range(1, len(odd) + 1)]


def test_padded_date_and_the_day_of_the_run_are_valid(tmp_path):
    con = run(tmp_path, conditions=[{"START": " 2020-01-01 "}, {"START": "2021-12-31"}])
    assert rows(con, "start_date", "conditions") == [(date(2020, 1, 1),), (TODAY,)]
    assert log(con) == []


def test_stop_date_rules_keep_the_start(tmp_path):
    stops = ["", "2020-01-01", "2020-02-30", "2019-12-31", "2022-01-01"]
    events = [{"CODE": f"c{n}", "STOP": stop} for n, stop in enumerate(stops, start=1)]
    con = run(tmp_path, conditions=events, medications=events)
    start = date(2020, 1, 1)
    for file in ("conditions", "medications"):
        found = rows(con, "code, start_date, stop_date", file)
        assert [day for _, day, _ in found] == [start] * 5
        assert [stop for *_, stop in found] == [None, start, None, None, date(2022, 1, 1)]
        assert rules(con, file) == [
            (3, "bad_stop_date"),
            (4, "stop_before_start"),
            (5, "future_stop"),
        ]


def test_impossible_death_date_is_cleared(tmp_path):
    deaths = ["1970-06-14", "1970-06-15", "2021-12-31", "2022-01-01", "0000-00-00"]
    con = run(tmp_path, patients=[{"Id": f"p{n}", "DEATHDATE": d} for n, d in enumerate(deaths)])
    kept = [day for _, day in rows(con, "pid, death_date", "patients")]
    assert kept == [None, date(1970, 6, 15), TODAY, None, None]
    assert rules(con, "patients") == [(n, "bad_death_date") for n in (1, 4, 5)]


def test_event_on_the_day_of_death_is_not_flagged(tmp_path):
    events = [{"START": "2020-01-01"}, {"START": "2020-01-02"}]
    con = run(tmp_path, patients=[{"DEATHDATE": "2020-01-01"}], conditions=events)
    assert log(con) == [("conditions", 2, "after_death", "flagged")]
    assert len(rows(con, "code", "conditions")) == 2


# --- Text -----------------------------------------------------------------------------------


def test_quotes_and_long_text_survive(tmp_path):
    odd = "a \"b\" 'c' \\ , ; -- é"
    con = run(
        tmp_path,
        conditions=[{"DESCRIPTION": odd}, {"CODE": " c2 ", "DESCRIPTION": "x" * 1_000_000}],
    )
    assert rows(con, "code, description", "conditions") == [("c1", odd), ("c2", "x" * 1_000_000)]


def test_drug_names_are_split_into_ingredients(tmp_path):
    con = run(tmp_path, medications=[{}, {"CODE": "c2", "DESCRIPTION": ""}])
    assert rows(con, "code, ingredients", "medications") == [("c1", ["metformin"]), ("c2", [])]
    assert rules(con, "medications") == [(2, "no_generic_name")]


# --- Lab values and units -------------------------------------------------------------------


def test_exactly_five_point_seven_stays_exact(tmp_path):
    con = run(tmp_path, observations=[{"VALUE": "5.7"}])
    assert rows(con, "value_num", "observations") == [(Decimal("5.7"),)]
    assert rows(con, "count(*)", "observations WHERE value_num > 5.7") == [(0,)]
    assert rows(con, "count(*)", "observations WHERE value_num = 5.7") == [(1,)]


def test_a1c_in_mmol_per_mol_is_converted(tmp_path):
    # By hand: 50 x 0.09148 + 2.152 = 6.726 and 48 x 0.09148 + 2.152 = 6.54304.
    assert a1c(tmp_path, "50", "48", unit=" MMOL/mol ") == [
        (Decimal("6.726"), "%", "unit_converted"),
        (Decimal("6.54304"), "%", "unit_converted"),
    ]


def test_unit_spelling_keeps_the_value(tmp_path):
    assert labs(tmp_path, ("1742-6", "30", "[iU]/L"), ("33914-3", "90", "mL/min")) == [
        (Decimal(30), "U/L", "unit_spelling"),
        (Decimal(90), "mL/min/{1.73_m2}", "unit_spelling"),
    ]


def test_mislabelled_protein_and_globulin_on_both_sides_of_their_limits(tmp_path):
    protein, globulin = "2885-2", "10834-0"
    assert labs(
        tmp_path,
        (protein, "19.9", "g/dL"),
        (protein, "20", "g/dL"),
        (protein, "70", "g/L"),
        (globulin, "9.9", "g/L"),
        (globulin, "10", "g/L"),
        (globulin, "3", "g/dL"),
    ) == [
        (Decimal("19.9"), "g/dL"),
        (Decimal(2), "g/dL", "unit_mislabelled"),
        (Decimal(7), "g/dL", "unit_converted"),
        (Decimal("9.9"), "g/dL", "unit_mislabelled"),
        (Decimal(1), "g/dL", "unit_converted"),
        (Decimal(3), "g/dL"),
    ]


def test_unknown_and_blank_units_and_unknown_codes(tmp_path):
    assert labs(
        tmp_path,
        ("4548-4", "5", "mg"),
        ("4548-4", "5", ""),
        ("4548-4", "5", "null"),
        ("4548-4", "high", "mg"),
        ("x-1", "5", "mg"),
        ("x-1", "5", ""),
    ) == [
        ("unknown_unit",),
        ("unknown_unit",),
        ("unknown_unit",),
        ("high", "mg", "not_a_number"),
        (Decimal(5), "mg", "unit_not_in_table"),
        ("unknown_unit",),  # the file gives x-1 in mg, so a result without a unit is unclear
    ]


def test_limits_are_inclusive(tmp_path):
    assert a1c(tmp_path, "0.09", "0.1", "3.9", "4", "20", "20.1", "25", "25.1") == [
        ("impossible_value",),
        (Decimal("0.1"), "%", "unusual_value"),
        (Decimal("3.9"), "%", "unusual_value"),
        (Decimal(4), "%"),
        (Decimal(20), "%"),
        (Decimal("20.1"), "%", "unusual_value"),
        (Decimal(25), "%", "unusual_value"),
        ("impossible_value",),
    ]


def test_limits_apply_after_conversion(tmp_path):
    # By hand: 250 x 0.09148 + 2.152 = 25.022, over the limit of 25.
    assert a1c(tmp_path, "250", unit="mmol/mol") == [("impossible_value",)]


def test_text_that_only_looks_like_a_number_is_never_a_number(tmp_path):
    texts = ["NaN", "nan", "Infinity", "-Infinity", "5,7", "5.7%", "0x10", "--5", "true"]
    texts += ["٥.٧", "５.７"]
    assert a1c(tmp_path, *texts) == [(text, "%", "not_a_number") for text in texts]


def test_scientific_notation_and_large_numbers(tmp_path):
    assert labs(
        tmp_path,
        ("4548-4", "1e3", "%"),
        ("4548-4", "57e-1", "%"),
        ("x-1", "1e3", "u"),
        ("x-1", "99999999999", "u"),
    ) == [
        ("impossible_value",),
        (Decimal("5.7"), "%"),
        (Decimal(1000), "u", "unit_not_in_table"),
        (Decimal(99999999999), "u", "unit_not_in_table"),
    ]


def test_number_too_large_to_store_has_no_numeric_value(tmp_path):
    con = run(tmp_path, observations=[{"VALUE": "1e400"}, {"VALUE": "9" * 400}])
    assert rows(con, "value_num", "observations") == [(None,), (None,)]


def test_text_and_blank_results(tmp_path):
    con = run(
        tmp_path,
        observations=[
            {"DESCRIPTION": "a", "VALUE": " Never smoker ", "UNITS": "", "TYPE": "text"},
            {"DESCRIPTION": "b", "VALUE": "  ", "TYPE": "text"},
            {"DESCRIPTION": "c", "VALUE": "x" * 1000, "TYPE": "text"},
        ],
    )
    assert rows(con, "description, value_num, value_text", "observations") == [
        ("a", None, "Never smoker"),
        ("b", None, None),
        ("c", None, "x" * 1000),
    ]
    assert rules(con, "observations") == [(2, "blank_value")]


def test_two_results_at_the_same_time_are_both_kept_and_flagged(tmp_path):
    con = run(tmp_path, observations=[{}, {"VALUE": "6"}, {"DATE": "2020-01-02"}])
    assert len(rows(con, "value_num", "observations")) == 3
    assert rules(con, "observations") == [(n, "same_key_different_value") for n in (1, 2)]


def test_number_with_an_underscore_is_not_a_number(tmp_path):
    assert a1c(tmp_path, "1_0") == [("1_0", "%", "not_a_number")]


# --- Extra columns --------------------------------------------------------------------------


@pytest.mark.parametrize(("file", "column"), [("patients", "pid"), ("conditions", "day")])
def test_extra_column_cannot_change_the_result(tmp_path, file, column):
    """load_folder accepts extra columns, so their names must not disturb the cleaning."""
    con = run(tmp_path, **({"conditions": [{}]} | {file: [{column: "x"}]}))
    assert rows(con, "pid", "patients") == [("p1",)]
    assert rows(con, "pid, start_date", "conditions") == [("p1", date(2020, 1, 1))]
    assert log(con) == []
