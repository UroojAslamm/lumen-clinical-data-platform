"""Hand-worked cases for the independent second opinion. All patients here are invented."""

import csv
import sys
from datetime import date, timedelta
from decimal import Decimal

import pytest

from verify.second_opinion import Question, _run, completed_years, main, parse_day, second_opinion

HEADERS = {
    "patients": "Id,BIRTHDATE,DEATHDATE",
    "conditions": "START,STOP,PATIENT,ENCOUNTER,CODE,DESCRIPTION",
    "medications": "START,STOP,PATIENT,PAYER,ENCOUNTER,CODE,DESCRIPTION",
    "observations": "DATE,PATIENT,ENCOUNTER,CODE,DESCRIPTION,VALUE,UNITS,TYPE",
}


def born(day="1960-05-05", patient="p1"):
    return [patient, day, ""]


def diagnosis(patient="p1", start="2009-01-01", code="44054006", text="Diabetes"):
    return [start, "", patient, "e", code, text]


def drug(start="2010-01-01T08:00:00Z", patient="p1", text="Metformin 500 MG Oral Tablet"):
    return [start, "", patient, "y", "e", "860975", text]


def hba1c(day="2011-01-01T08:00:00Z", value="7.0", units="%", patient="p1", code="4548-4"):
    return [day, patient, "e", code, "Hemoglobin A1c", value, units, "numeric"]


@pytest.fixture
def folder(tmp_path):
    """Return a writer; any file not given gets rows that make p1 match."""

    def write(**changes):
        files = {
            "patients": [born()],
            "conditions": [diagnosis()],
            "medications": [drug()],
            "observations": [hba1c()],
        } | changes
        for name, rows in files.items():
            with (tmp_path / f"{name}.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(HEADERS[name].split(","))
                writer.writerows(rows)
        return tmp_path

    return write


def test_simple_match_and_result_shape(folder):
    assert second_opinion(folder()) == {
        "answer": 1,
        "patients": {"p1"},
        "records": {
            "patients.csv": 1,
            "conditions.csv": 1,
            "medications.csv": 1,
            "observations.csv": 1,
        },
    }


@pytest.mark.parametrize(
    ("birthday", "start", "expected"),
    [
        ("1992-01-02", "2010-01-01", 0),  # 17, one day short
        ("1992-01-01", "2010-01-01", 1),  # exactly 18
        ("2000-02-29", "2018-02-28", 0),  # leap-day birthday not yet reached
        ("2000-02-29", "2018-03-01", 1),  # reached on 1 March
        ("", "2010-01-01", 0),  # age unknown
        ("1960-02-30", "2010-01-01", 0),  # not a real birth date
    ],
)
def test_age_at_first_metformin(folder, birthday, start, expected):
    data = folder(
        patients=[born(birthday)], medications=[drug(start)], observations=[hba1c("2019-01-01")]
    )
    assert second_opinion(data)["answer"] == expected


def test_leap_day_birthday_in_a_leap_year():
    assert completed_years(date(2000, 2, 29), date(2020, 2, 28)) == 19
    assert completed_years(date(2000, 2, 29), date(2020, 2, 29)) == 20


@pytest.mark.parametrize(
    ("value", "units", "expected"),
    [
        ("5.7", "%", 0),
        ("5.70", "%", 0),
        ("5.71", "%", 1),
        ("38", "mmol/mol", 0),  # 5.62824 percent
        ("39", "mmol/mol", 1),  # 5.71972 percent
        ("7.0", "mg/dL", 0),
        ("7.0", "", 0),
        ("", "%", 0),
        ("high", "%", 0),
        ("NaN", "%", 0),
        ("Infinity", "%", 0),
    ],
)
def test_value_and_units(folder, value, units, expected):
    data = folder(observations=[hba1c(value=value, units=units)])
    assert second_opinion(data)["answer"] == expected


@pytest.mark.parametrize(
    ("start", "taken", "expected"),
    [
        ("2010-01-01T08:00:00Z", "2010-01-01T20:00:00Z", 0),  # same day, later hour
        ("2010-01-01", "2009-12-31", 0),  # before the first metformin date
        ("2010-01-01T23:30:00Z", "2010-01-02T00:10:00Z", 1),  # next day as written
        ("2010-01-01T00:10:00Z", "2010-01-01T23:50:00Z", 0),  # same day as written
        ("2010-01-01", "2010-01-02T00:00:00Z", 1),  # plain date against timestamp
        ("2010-01-01", "2010-02-30", 0),  # not a real date
        ("2010-01-01", "", 0),
        ("", "2011-01-01", 0),
    ],
)
def test_test_day_against_start_day(folder, start, taken, expected):
    data = folder(medications=[drug(start)], observations=[hba1c(taken)])
    assert second_opinion(data)["answer"] == expected


def test_first_date_is_the_earliest_of_unsorted_rows(folder):
    # The only high test falls between the two starts, so the later start would miss it.
    data = folder(
        medications=[drug("2015-01-01"), drug("2010-01-01"), drug("2017-01-01")],
        observations=[hba1c("2012-01-01")],
    )
    assert second_opinion(data)["answer"] == 1


def test_age_uses_the_earliest_start(folder):
    # 17 at the earliest start, 22 at the later one.
    data = folder(
        patients=[born("1993-01-01")],
        medications=[drug("2015-01-01"), drug("2010-06-01")],
        observations=[hba1c("2016-01-01")],
    )
    assert second_opinion(data)["answer"] == 0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("sitagliptin 50 MG / METFORMIN hydrochloride 500 MG Oral Tablet", 1),
        ("Insulin human 100 UNT/ML", 0),
        ("", 0),
    ],
)
def test_drug_name(folder, text, expected):
    assert second_opinion(folder(medications=[drug(text=text)]))["answer"] == expected


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([diagnosis(code="15777000", text="Prediabetes")], 0),
        ([diagnosis(start="2020-01-01")], 1),  # diagnosed after metformin and after the test
        ([diagnosis(start="")], 0),  # any real date counts, but no date does not
        ([diagnosis(start="2019-02-30")], 0),
        ([diagnosis(start="2999-01-01")], 0),
        ([], 0),
    ],
)
def test_diagnosis(folder, rows, expected):
    assert second_opinion(folder(conditions=rows))["answer"] == expected


def test_another_lab_code_does_not_count(folder):
    assert second_opinion(folder(observations=[hba1c(code="2339-0")]))["answer"] == 0


def test_unknown_patient_is_skipped(folder):
    data = folder(
        conditions=[diagnosis("ghost")],
        medications=[drug(patient="ghost")],
        observations=[hba1c(patient="ghost")],
    )
    result, skips = _run(data, Question())
    assert result["answer"] == 0
    assert skips["metformin: patient not in patients.csv"] == 1
    assert skips["HbA1c: patient not in patients.csv"] == 1


def test_duplicate_rows_count_the_patient_once(folder):
    result = second_opinion(
        folder(
            patients=[born(), born()],
            conditions=[diagnosis()] * 2,
            medications=[drug()] * 2,
            observations=[hba1c()] * 3,
        )
    )
    assert result["answer"] == 1
    assert result["records"]["observations.csv"] == 3


def test_metformin_dated_before_birth_is_not_the_first_date(folder):
    # Taking 1950 as the first date would give a negative age and lose the patient.
    data = folder(medications=[drug("1950-01-01"), drug("2010-01-01")])
    result, skips = _run(data, Question())
    assert result["answer"] == 1
    assert skips["metformin: date before birth"] == 1


def test_future_dates_are_skipped(folder):
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    result, skips = _run(folder(observations=[hba1c(tomorrow)]), Question())
    assert result["answer"] == 0
    assert skips["HbA1c: date after today"] == 1


def test_wrong_width_rows_are_skipped_but_counted(folder):
    result, skips = _run(folder(observations=[[*hba1c(), "extra"], hba1c()[:-1]]), Question())
    assert result["answer"] == 0
    assert result["records"]["observations.csv"] == 2
    assert skips["observations.csv: wrong number of columns"] == 2


@pytest.mark.parametrize("text", ["20200101", "2020-W01-1", "2020-1-1", "2021-02-29", "", "x"])
def test_only_real_calendar_dates_parse(text):
    assert parse_day(text) is None


def test_several_patients(folder):
    data = folder(
        patients=[born(patient=name) for name in ("p1", "p2", "p3")],
        conditions=[diagnosis(name) for name in ("p1", "p2", "p3")],
        medications=[drug(patient=name) for name in ("p1", "p2")],
        observations=[
            hba1c(patient="p1", value="5.7"),
            hba1c(patient="p1", value="5.8"),
            hba1c(patient="p2", value="5.6"),
            hba1c(patient="p3", value="9.0"),
        ],
    )
    assert second_opinion(data)["patients"] == {"p1"}


def test_command_line_prints_no_patient(folder, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["second_opinion", "--data", str(folder())])
    main()
    assert capsys.readouterr().out.splitlines() == [
        "patients.csv: 1 records",
        "conditions.csv: 1 records",
        "medications.csv: 1 records",
        "observations.csv: 1 records",
        "answer: 1",
    ]


def test_mmol_threshold_arithmetic():
    assert Decimal("0.09148") * 39 + Decimal("2.152") == Decimal("5.71972")
