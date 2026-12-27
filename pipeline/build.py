"""Runs every step in order. A new release replaces the last one only if every check passes."""

import csv
import hashlib
import hmac
import json
import os
import shutil
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import duckdb

from api.cohort import cohort
from api.guard import Guard
from api.spec import CohortSpec, load_spec
from pipeline.answers import RESEARCH_QUESTION, release_answers
from pipeline.clean import clean
from pipeline.load import find_files, load_folder
from pipeline.reconcile import normalization_counts, reconcile, rule_counts
from privacy.identifiers import Identifiers
from privacy.keys import load_key, restrict_to_owner
from privacy.leakscan import scan
from privacy.pseudonym import pseudonym
from privacy.release import build_release
from redteam.sample import sample
from verify.second_opinion import Question, second_opinion

ROOT = Path(__file__).resolve().parent.parent
OWN_TEXT = ("pipeline", "api", "queries")  # every fixed sentence in a report comes from here
KEY_FILE = Path(os.environ.get("LUMEN_KEY_FILE", ROOT / ".lumen" / "secret.key"))


class CheckFailed(Exception):
    """A safety or correctness check did not pass, so nothing may be released."""


def build(data: Path, out: Path) -> dict:
    """Run the whole pipeline and return its report."""
    find_files(data)
    private_dir, new_release = out / "private", out / "unchecked"
    private_dir.mkdir(parents=True, exist_ok=True)
    restrict_to_owner(private_dir)
    staging_file = private_dir / "staging.duckdb"
    _delete(staging_file, new_release)
    new_release.mkdir()

    try:
        question = load_spec(RESEARCH_QUESTION)
        with ProcessPoolExecutor(1) as other_process:
            independent = other_process.submit(second_opinion, data, _as_plain_question(question))
            with duckdb.connect(str(staging_file)) as staging:
                staging.execute("SET memory_limit = '2GB'")
                report = _build(data, staging, independent, new_release, private_dir)
        _delete(out / "release")
        new_release.rename(out / "release")
        return report
    finally:
        _delete(staging_file, new_release)


def _build(data, staging, independent, release_dir: Path, private_dir: Path) -> dict:
    if not KEY_FILE.exists() and (private_dir / "guard.duckdb").exists():
        print("WARNING: the secret key is missing. A new key changes every pseudonym, and the")
        print("guard starts with an empty history. Restore the old key to avoid this.")
    key = load_key(KEY_FILE)
    question = load_spec(RESEARCH_QUESTION)

    _step("Reading the four files")
    records = load_folder(staging, data)

    _step("Cleaning and logging every decision")
    clean(staging, date.today())
    files = reconcile(staging, records)

    _step("Replacing identities and shifting dates")
    database = release_dir / "lumen.duckdb"
    build_release(staging, database, key)

    _step("Checking the answer in three independent ways")
    opinion = independent.result()
    with duckdb.connect(str(database), read_only=True) as release:
        checks = [
            _check_records(records, opinion["records"]),
            _check_answers(key, *(cohort(con, question) for con in (staging, release)), opinion),
        ]
        dataset_id = _dataset_id(data, key)
        guard = Guard(private_dir / "guard.duckdb", dataset_id, population(release))
        answers = release_answers(release, staging, guard, key)

    _step("Searching every output for original identities")
    _export_quarantine(staging, release_dir / "quarantine.csv")
    report = {
        "dataset_id": dataset_id,
        "run_date": date.today().isoformat(),
        "files": files,
        "rules": rule_counts(staging),
        "normalized": normalization_counts(staging),
        **answers,
        "checks": checks,
    }
    _write_json(release_dir / "report.json", report)
    checks.append(_check_leaks(staging, release_dir))
    _write_json(release_dir / "report.json", report)

    _step("Preparing a small sample for the attacks")
    sample(data, private_dir / "sample", patients=100)
    return report


def _check_records(ours: dict[str, int], theirs: dict[str, int]) -> dict:
    if ours != {Path(name).stem: count for name, count in theirs.items()}:
        raise CheckFailed("Two independent readers counted different numbers of records.")
    return {"name": "Record count", "detail": "Two independent readers counted the same records."}


def _as_plain_question(spec: CohortSpec) -> Question:
    """Hand the question to the independent check, which knows only type 2 diabetes style questions:
    one diagnosis, a first metformin date and a later HbA1c."""
    covered = (
        spec.diagnosis
        and spec.drug
        and spec.drug.ingredient == "metformin"
        and spec.drug.form == "any"
        and spec.lab
        and spec.lab.code == "4548-4"
        and spec.lab.when != "any"
    )
    if not covered:
        raise CheckFailed(
            f"The independent check cannot repeat the question in {RESEARCH_QUESTION.name}. "
            "For any other question use: python run.py query <file>"
        )
    return Question(
        diagnosis=spec.diagnosis.code,
        min_age=spec.min_age_at_drug_start or 0,
        op=spec.lab.op,
        percent=spec.lab.value,
        same_day_counts=spec.lab.when == "same_day_or_after_first_drug",
    )


def _check_answers(key: bytes, cleaned: set[str], released: set[str], opinion: dict) -> dict:
    """The raw files, the cleaned data and the shifted release must give the same patients."""
    if cleaned != opinion["patients"]:
        raise CheckFailed("The cleaned data and the independent check give different patients.")
    if released != {pseudonym(key, pid) for pid in cleaned}:
        raise CheckFailed("Pseudonyms or date shifting changed the answer.")
    return {
        "name": "Research answer",
        "detail": "The raw files, the cleaned data and the shifted release give the same patients.",
    }


def _check_leaks(staging: duckdb.DuckDBPyConnection, release_dir: Path) -> dict:
    """Search what the pipeline wrote, and the hand-written web files and documents."""
    own_files = [path for folder in OWN_TEXT for path in sorted((ROOT / folder).rglob("*.*"))]
    own_text = " ".join(p.read_text("utf-8") for p in own_files if p.suffix in (".py", ".yaml"))
    identifiers = Identifiers.from_raw(staging, own_text)
    written_by_hand = [folder for folder in (ROOT / "web", ROOT / "docs") if folder.exists()]
    hits = scan(identifiers, [release_dir])
    hits += scan(identifiers, written_by_hand, single_names=False)
    if hits:
        places = "\n".join(f"  {hit}" for hit in hits[:10])
        raise CheckFailed(f"The leak scan found {len(hits)} original identities:\n{places}")
    return {
        "name": "Leak scan",
        "detail": "No original identity was found in any output. "
        f"{identifiers.skipped_names} single names were not searched because they are also "
        "ordinary or clinical words.",
    }


def _dataset_id(data: Path, key: bytes) -> str:
    """The same four files always get the same ID. The ID reveals nothing about them."""
    digest = hmac.new(key, b"dataset:", hashlib.sha256)
    for name in ("patients", "conditions", "medications", "observations"):
        with (data / f"{name}.csv").open("rb") as file:
            digest.update(hashlib.file_digest(file, "sha256").digest())
    return f"D-{digest.hexdigest()[:16]}"


def population(con: duckdb.DuckDBPyConnection) -> set[str]:
    return {pid for (pid,) in con.execute("SELECT pid FROM patients").fetchall()}


def _export_quarantine(con: duckdb.DuckDBPyConnection, path: Path) -> None:
    columns = ("file", "row_number", "rule", "action", "reason")
    rows = con.execute("SELECT * FROM quarantine ORDER BY file, row_number, rule").fetchall()
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows(rows)


def _write_json(path: Path, content: dict) -> None:
    path.write_text(json.dumps(content, indent=2), encoding="utf-8")


def _delete(*paths: Path) -> None:
    """Delete files or folders, if they exist. DuckDB can leave a .wal file next to a database."""
    for path in paths:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)
            path.with_name(path.name + ".wal").unlink(missing_ok=True)


def _step(text: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)
