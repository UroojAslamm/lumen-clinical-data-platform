"""Every attack runs against the real code, on a small copy of the given data."""

import csv
import re

import pytest
from conftest import DATA

from redteam import attacks, report
from redteam.attacks import ATTACKS, GOT_THROUGH, run_attack

EXPECTED = {
    "hba1c_other_unit": ("repaired", "unit_converted"),
    "hba1c_unknown_unit": ("blocked", "unknown_unit"),
    "impossible_value": ("blocked", "impossible_value"),
    "impossible_date": ("blocked", "bad_date"),
    "future_date": ("blocked", "future_date"),
    "before_birth": ("blocked", "before_birth"),
    "unknown_patient": ("blocked", "unknown_patient"),
    "exact_duplicate": ("removed", "exact_duplicate"),
    "blank_patient": ("blocked", "missing_required"),
    "stop_before_start": ("repaired", "stop_before_start"),
    "missing_field": ("blocked", "malformed_row"),
    "sql_in_data": ("flagged", "not_a_number"),
    "small_group": ("refused", "small_count"),
    "differencing": ("refused", "differencing"),
    "sql_in_query": ("refused", "string_pattern_mismatch"),
    "unknown_field": ("refused", "extra_forbidden"),
    "free_sql": ("refused", "extra_forbidden"),
}


def test_every_attack_has_an_expected_result():
    assert [attack.name for attack in ATTACKS] == list(EXPECTED)


@pytest.mark.parametrize("name", EXPECTED)
def test_attack_is_stopped_by_the_expected_rule(sample_folder, name):
    result = run_attack(name, sample_folder)
    assert (result.outcome, result.rule) == EXPECTED[name]
    assert result.reason


def test_an_unlogged_bad_row_counts_as_got_through(sample_folder, monkeypatch):
    def clean_without_log(con, today):
        real_clean(con, today)
        con.execute("DELETE FROM quarantine")

    real_clean = attacks.clean
    monkeypatch.setattr(attacks, "clean", clean_without_log)
    assert run_attack("future_date", sample_folder).outcome == GOT_THROUGH


def test_a_changed_answer_counts_as_got_through(sample_folder, monkeypatch):
    def clean_and_lose_patients(con, today):
        real_clean(con, today)
        con.execute("DELETE FROM patients")

    real_clean = attacks.clean
    monkeypatch.setattr(attacks, "clean", clean_and_lose_patients)
    assert run_attack("before_birth", sample_folder).outcome == GOT_THROUGH


def test_report_passes_and_shows_no_patient(sample_folder, capsys):
    assert report.main(sample_folder) == 0
    printed = capsys.readouterr().out
    assert "0 got through" in printed

    with (sample_folder / "patients.csv").open(encoding="utf-8", newline="") as file:
        ids = [row["Id"] for row in csv.DictReader(file)]
    shows_an_id = any(patient_id in printed for patient_id in ids)
    assert not shows_an_id
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}", printed)


def test_report_fails_when_an_attack_gets_through(monkeypatch, tmp_path):
    result = attacks.AttackResult("a", "A", "input", GOT_THROUGH, "", "reason")
    monkeypatch.setattr(report, "run_attacks", lambda sample: [result])
    assert report.main(tmp_path) == 1


def test_the_sample_keeps_no_identity(sample_folder):
    def values(folder, file, columns):
        with (folder / f"{file}.csv").open(encoding="utf-8", newline="") as source:
            rows = csv.DictReader(source)
            return {row[column] for row in rows for column in columns if row[column]}

    private = ["SSN", "DRIVERS", "PASSPORT", "FIRST", "LAST", "MAIDEN", "ADDRESS", "ZIP", "LAT"]
    assert not values(sample_folder, "patients", private)
    keeps_an_id = values(sample_folder, "patients", ["Id"]) & values(DATA, "patients", ["Id"])
    assert not keeps_an_id
