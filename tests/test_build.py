"""The whole run, from CSV files to report, on a small folder with an answer worked out by hand."""

import csv
import json

import pytest

import run
from api.spec import load_spec
from pipeline import build as pipeline_build
from pipeline.build import CheckFailed, build
from pipeline.load import REQUIRED_COLUMNS, DataFolderError

METFORMIN = "Metformin hydrochloride 500 MG Oral Tablet"
COMBINATION = "Glipizide 5 MG / metformin hydrochloride 500 MG Oral Tablet"
START = "2015-06-01"

# group: (patients, birth date, diagnosis, drug, day of the HbA1c, HbA1c)
GROUPS = {
    "match": (20, "1960-01-01", "44054006", METFORMIN, "2016-01-01", "6.5"),
    "match on a combination drug": (10, "1960-01-01", "44054006", COMBINATION, "2016-01-01", "6.5"),
    "exactly 5.7": (10, "1960-01-01", "44054006", METFORMIN, "2016-01-01", "5.7"),
    "same day only": (10, "1960-01-01", "44054006", METFORMIN, START, "6.5"),
    "turns 18 later that year": (10, "1997-12-31", "44054006", METFORMIN, "2016-01-01", "6.5"),
    "prediabetes": (10, "1960-01-01", "15777000", METFORMIN, "2016-01-01", "6.5"),
}


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("data")
    rows = {file: [] for file in REQUIRED_COLUMNS}
    for size, birth, diagnosis, drug, day, value in GROUPS.values():
        for _ in range(size):
            pid = f"patient-{len(rows['patients']):05}"
            common = {"PATIENT": pid, "ENCOUNTER": f"visit-{pid}"}
            rows["patients"].append({"Id": pid, "BIRTHDATE": birth, "LAST": f"Zyxwv{pid[-5:]}"})
            rows["conditions"].append({**common, "START": "2015-01-01", "CODE": diagnosis})
            rows["medications"].append(
                {**common, "START": f"{START}T08:00:00Z", "CODE": "1", "DESCRIPTION": drug}
            )
            rows["observations"].append(
                {**common, "DATE": f"{day}T08:00:00Z", "CODE": "4548-4", "VALUE": value}
                | {"UNITS": "%", "TYPE": "numeric"}
            )
    for file, columns in REQUIRED_COLUMNS.items():
        with (folder / f"{file}.csv").open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, columns)
            writer.writeheader()
            writer.writerows(rows[file])
    return folder


@pytest.fixture(autouse=True)
def test_key(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline_build, "KEY_FILE", tmp_path / "secret.key")


@pytest.fixture
def out(tmp_path):
    return tmp_path / "out"


def counts(lines):
    return {line["label"]: line.get("count", line.get("rule")) for line in lines}


def run_command(monkeypatch, *arguments):
    monkeypatch.setattr("sys.argv", ["run.py", *map(str, arguments)])
    return run.main()


def test_every_number_in_the_report(data, out):
    report = build(data, out)
    assert report["answer"]["count"] == 30
    assert list(counts(report["waterfall"]).values()) == [60, 60, 50, 30]
    assert counts(report["stability"]) == {
        "HbA1c at or above the limit": 40,
        "Same-day results included": 40,
        "Metformin as the only ingredient": 20,
        "Age from the year of birth only": 40,
    }
    assert [check["name"] for check in report["checks"]] == [
        "Record count",
        "Research answer",
        "Leak scan",
    ]
    assert json.loads((out / "release" / "report.json").read_text("utf-8")) == report
    left = {path.name for path in out.iterdir()} | {p.name for p in (out / "private").iterdir()}
    assert left == {"private", "release", "guard.duckdb", "sample"}  # no staging data


def test_a_failed_check_keeps_the_last_release(data, out, monkeypatch):
    build(data, out)
    before = (out / "release" / "report.json").read_bytes()

    def leave_a_name(con, path):
        path.write_text("Zyxwv00001", encoding="utf-8")

    monkeypatch.setattr(pipeline_build, "_export_quarantine", leave_a_name)
    with pytest.raises(CheckFailed, match="leak scan") as error:
        build(data, out)
    assert "Zyxwv" not in str(error.value)
    assert (out / "release" / "report.json").read_bytes() == before
    assert not (out / "unchecked").exists()
    assert not list((out / "private").glob("staging*"))

    with pytest.raises(DataFolderError):
        build(data / "mistyped", out)
    assert (out / "release" / "report.json").read_bytes() == before


def test_a_small_change_to_the_question_is_checked_too(data, out, tmp_path, monkeypatch):
    changed = tmp_path / "question.yaml"
    text = pipeline_build.RESEARCH_QUESTION.read_text("utf-8")
    changed.write_text(text.replace('">"', '">="').replace("18", "17"), encoding="utf-8")
    monkeypatch.setattr(pipeline_build, "RESEARCH_QUESTION", changed)
    monkeypatch.setattr("pipeline.answers.RESEARCH_QUESTION", changed)
    assert build(data, out)["answer"]["count"] == 50


def test_a_question_the_independent_check_cannot_repeat_is_refused(tmp_path):
    other = tmp_path / "question.yaml"
    other.write_text("drug: {ingredient: insulin}", encoding="utf-8")
    with pytest.raises(CheckFailed, match="run.py query"):
        pipeline_build._as_plain_question(load_spec(other))


def test_different_patients_stop_the_run():
    key = b"k" * 32
    released = {pipeline_build.pseudonym(key, pid) for pid in ("a", "b")}
    check = pipeline_build._check_answers
    assert check(key, {"a", "b"}, released, {"patients": {"a", "b"}})
    with pytest.raises(CheckFailed, match="independent"):
        check(key, {"a", "b"}, released, {"patients": {"a", "c"}})
    with pytest.raises(CheckFailed, match="shifting"):
        check(key, {"a", "c"}, released, {"patients": {"a", "c"}})


def test_commands(data, out, tmp_path, monkeypatch, capsys):
    assert run_command(monkeypatch, "redteam", "--out", out) == 1
    assert "No finished run" in capsys.readouterr().err

    assert run_command(monkeypatch, "--data", data, "--out", out) == 0
    assert capsys.readouterr().out.rstrip().endswith("30")

    question = tmp_path / "query.yaml"
    question.write_text('diagnosis: {code: "15777000"}', encoding="utf-8")
    assert run_command(monkeypatch, "query", question, "--out", out) == 0
    assert capsys.readouterr().out.rstrip().endswith("10")

    question.write_text("sql: SELECT 1", encoding="utf-8")
    assert run_command(monkeypatch, "query", question, "--out", out) == 1
    assert "not valid" in capsys.readouterr().err

    assert run_command(monkeypatch, "redteam", "--out", out) == 0
    assert " 0 got through" in capsys.readouterr().out
    assert run_command(monkeypatch, "guard-reset", "--out", out) == 0
