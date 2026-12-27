"""LUMEN: raw patient records in, private and queryable counts out.

python run.py --data <folder>            run the whole pipeline
python run.py --data <folder> --serve    run it, then open the web app
python run.py serve                      open the web app on the last run
python run.py redteam                    attack the last run and print each response
python run.py guard-reset                forget earlier answers (operator only)
"""

import argparse
import csv
import hashlib
import hmac
import json
import os
import sys
import time
import webbrowser
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import duckdb

from api.guard import Guard
from pipeline.answers import release_answers, remember_published, research_cohort
from pipeline.clean import clean
from pipeline.load import DataFolderError, load_folder
from pipeline.reconcile import ReconciliationError, reconcile, rule_counts
from privacy.identifiers import Identifiers
from privacy.keys import KeyFileError, load_key, restrict_to_owner
from privacy.leakscan import scan
from privacy.pseudonym import pseudonym
from privacy.release import ReleaseError, build_release
from redteam.sample import sample
from verify.second_opinion import second_opinion

ROOT = Path(__file__).resolve().parent
KEY_FILE = Path(os.environ.get("LUMEN_KEY_FILE", ROOT / ".lumen" / "secret.key"))


class CheckFailed(Exception):
    """A safety or correctness check did not pass, so nothing may be released."""


def build(data: Path, out: Path) -> None:
    """Run every step. Any failure deletes the release and stops."""
    release_dir, private_dir = out / "release", out / "private"
    release_dir.mkdir(parents=True, exist_ok=True)
    private_dir.mkdir(parents=True, exist_ok=True)
    restrict_to_owner(private_dir)
    staging_file = private_dir / "staging.duckdb"
    _delete(*release_dir.iterdir(), *private_dir.glob("staging.duckdb*"))

    finished = False
    try:
        with ProcessPoolExecutor(1) as other_process:
            independent = other_process.submit(second_opinion, data)
            with duckdb.connect(str(staging_file)) as staging:
                staging.execute("SET memory_limit = '2GB'")
                _build(data, staging, independent, release_dir, private_dir)
        finished = True
    finally:
        _delete(*private_dir.glob("staging.duckdb*"))
        if not finished:
            _delete(*release_dir.iterdir())


def _build(data, staging, independent, release_dir: Path, private_dir: Path) -> None:
    if not KEY_FILE.exists() and (private_dir / "guard.duckdb").exists():
        print("WARNING: the secret key is missing. A new key changes every pseudonym, and the")
        print("guard starts with an empty history. Restore the old key to avoid this.")
    key = load_key(KEY_FILE)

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
            _check_answers(key, research_cohort(staging), research_cohort(release), opinion),
        ]
        dataset_id = _dataset_id(data, key)
        guard = Guard(private_dir / "guard.duckdb", dataset_id, _population(release))
        answers = release_answers(release, staging, guard, key)

    _step("Searching every output for original identities")
    _export_quarantine(staging, release_dir / "quarantine.csv")
    report = {
        "dataset_id": dataset_id,
        "run_date": date.today().isoformat(),
        "files": files,
        "rules": rule_counts(staging),
        **answers,
        "checks": checks,
    }
    _write_json(release_dir / "report.json", report)
    checks.append(_check_leaks(staging, release_dir))
    _write_json(release_dir / "report.json", report)

    _step("Preparing a small sample for the attacks")
    sample(data, private_dir / "sample", patients=100)
    _print_report(report)


def _check_records(ours: dict[str, int], theirs: dict[str, int]) -> dict:
    if ours != {Path(name).stem: count for name, count in theirs.items()}:
        raise CheckFailed("Two independent readers counted different numbers of records.")
    return {"name": "Record count", "detail": "Two independent readers counted the same records."}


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
    identifiers = Identifiers.from_raw(staging)
    hits = scan(identifiers, [release_dir])
    hits += scan(identifiers, [ROOT / "web", ROOT / "docs"], single_names=False)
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


def _population(con: duckdb.DuckDBPyConnection) -> set[str]:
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
    for path in paths:
        path.unlink()


def _step(text: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)


def _print_report(report: dict) -> None:
    print("\nRows")
    for row in report["files"]:
        print(
            f"  {row['file']:<13}{row['read']:>10,} read = {row['kept']:>10,} kept"
            f" + {row['rejected']:,} rejected + {row['removed']:,} removed"
        )
    print("\nRules that affected rows")
    for rule in report["rules"]:
        print(f"  {rule['file']:<13}{rule['rule']:<26}{rule['action']:<10}{rule['rows']:>8,}")
    print("\nChecks")
    for check in report["checks"]:
        print(f"  Passed  {check['name']}: {check['detail']}")
    for title in ("waterfall", "stability"):
        print(f"\n{title.capitalize()}")
        for step in report[title]:
            print(f"  {step['label']:<48}{_number(step)}")
    print("\nResearch question")
    print("  Patients aged 18 or over at their first metformin, with type 2 diabetes,")
    print("  and an HbA1c above 5.7% on a later day:")
    print(f"\n  {_number(report['answer'])}\n")


def _number(step: dict) -> str:
    return f"{step['count']:,}" if step["status"] == "answered" else f"hidden ({step['rule']})"


def serve(out: Path, port: int, open_browser: bool) -> None:
    import uvicorn

    from api.app import create_app

    if not (out / "release" / "report.json").exists():
        raise CheckFailed("No finished run was found. Run: python run.py --data <folder>")
    address = f"http://127.0.0.1:{port}"
    print(f"LUMEN is open at {address}  (press Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(address)
    app = create_app(out / "release", out / "private")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def red_team(out: Path) -> int:
    from redteam.report import main as attack

    if not (out / "private" / "sample").is_dir():
        raise CheckFailed("No finished run was found. Run: python run.py --data <folder>")
    return attack(out / "private" / "sample")


def guard_reset(out: Path) -> None:
    report = json.loads((out / "release" / "report.json").read_text(encoding="utf-8"))
    with duckdb.connect(str(out / "release" / "lumen.duckdb"), read_only=True) as release:
        guard = Guard(out / "private" / "guard.duckdb", report["dataset_id"], _population(release))
        guard.reset()
        remember_published(release, guard)
    print("The guard has forgotten all earlier answers, except the numbers in the report.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = ("build", "serve", "redteam", "guard-reset")
    parser.add_argument("command", nargs="?", default="build", choices=commands)
    parser.add_argument("--data", type=Path, help="folder with the four CSV files")
    parser.add_argument("--out", type=Path, default=ROOT / "out", help="output folder")
    parser.add_argument("--serve", action="store_true", help="open the web app after the run")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser")
    options = parser.parse_args()

    if options.command == "build" and options.data is None:
        parser.error("--data <folder> is required")
    try:
        if options.command == "redteam":
            return red_team(options.out)
        if options.command == "guard-reset":
            guard_reset(options.out)
            return 0
        if options.command == "build":
            build(options.data, options.out)
        if options.command == "serve" or options.serve:
            serve(options.out, options.port, not options.no_browser)
    except (CheckFailed, DataFolderError, KeyFileError, ReconciliationError, ReleaseError) as error:
        print(f"\nSTOPPED: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
