"""LUMEN: raw patient records in, private and queryable counts out.

python run.py --data <folder>            run the whole pipeline
python run.py --data <folder> --serve    run it, then open the web app
python run.py serve                      open the web app on the last run
python run.py query <file>               count one cohort from a small YAML file
python run.py redteam                    attack the last run and print each response
python run.py guard-reset                forget earlier answers (operator only)
"""

import argparse
import json
import sys
import webbrowser
from pathlib import Path

import duckdb
from pydantic import ValidationError

from api.cohort import cohort, waterfall
from api.guard import Answered, Guard
from api.spec import load_spec
from pipeline.answers import remember_published
from pipeline.build import CheckFailed, build, population
from pipeline.load import DataFolderError
from pipeline.reconcile import ReconciliationError
from privacy.keys import KeyFileError
from privacy.leakscan import LeakScanError
from privacy.release import ReleaseError

OUTPUT = Path(__file__).resolve().parent / "out"
EXPECTED_ERRORS = (
    CheckFailed,
    DataFolderError,
    FileNotFoundError,
    KeyFileError,
    LeakScanError,
    ReconciliationError,
    ReleaseError,
)


def print_report(report: dict) -> None:
    print("\nRows")
    for row in report["files"]:
        print(
            f"  {row['file']:<13}{row['read']:>10,} read = {row['kept']:>10,} kept"
            f" + {row['rejected']:,} rejected + {row['removed']:,} removed"
        )
    print("\nRules that affected rows")
    for rule in report["rules"]:
        print(f"  {rule['file']:<13}{rule['rule']:<26}{rule['action']:<10}{rule['rows']:>8,}")
    print("\nKept rows brought into one form")
    for line in report["normalized"]:
        print(f"  {line['label']:<62}{line['rows']:>10,}")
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


def query(file: Path, out: Path) -> None:
    """Count one cohort on the last release. The guard decides, exactly as in the API."""
    spec = load_spec(file)
    with _open_release(out) as release:
        for label, _ in waterfall(spec):
            print(f"  {label}")
        result = _guard(out, release).release(spec.title, cohort(release, spec))
    print(f"\n  {result.count:,}" if isinstance(result, Answered) else f"\n  {result.message}")


def serve(out: Path, port: int, open_browser: bool) -> None:
    import uvicorn

    from api.app import create_app

    _need_finished_run(out)
    address = f"http://127.0.0.1:{port}"
    print(f"LUMEN is open at {address}  (press Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(address)
    app = create_app(out / "release", out / "private")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def red_team(out: Path) -> int:
    from redteam.report import main as attack

    _need_finished_run(out)
    return attack(out / "private" / "sample")


def guard_reset(out: Path) -> None:
    with _open_release(out) as release:
        guard = _guard(out, release)
        guard.reset()
        remember_published(release, guard)
    print("The guard has forgotten all earlier answers, except the numbers in the report.")


def _need_finished_run(out: Path) -> None:
    if not (out / "release" / "report.json").exists():
        raise CheckFailed("No finished run was found. Run: python run.py --data <folder>")


def _open_release(out: Path) -> duckdb.DuckDBPyConnection:
    _need_finished_run(out)
    return duckdb.connect(str(out / "release" / "lumen.duckdb"), read_only=True)


def _guard(out: Path, release: duckdb.DuckDBPyConnection) -> Guard:
    report = json.loads((out / "release" / "report.json").read_text(encoding="utf-8"))
    return Guard(out / "private" / "guard.duckdb", report["dataset_id"], population(release))


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = ("build", "query", "serve", "redteam", "guard-reset")
    parser.add_argument("command", nargs="?", default="build", choices=commands)
    parser.add_argument("file", nargs="?", type=Path, help="cohort query, for the query command")
    parser.add_argument("--data", type=Path, help="folder with the four CSV files")
    parser.add_argument("--out", type=Path, default=OUTPUT, help="output folder")
    parser.add_argument("--serve", action="store_true", help="open the web app after the run")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser")
    options = parser.parse_args()

    if options.command == "build" and options.data is None:
        parser.error("--data <folder> is required")
    if options.command == "query" and options.file is None:
        parser.error("name a query file, for example queries/examples/metformin.yaml")
    try:
        if options.command == "redteam":
            return red_team(options.out)
        if options.command == "query":
            query(options.file, options.out)
            return 0
        if options.command == "guard-reset":
            guard_reset(options.out)
            return 0
        if options.command == "build":
            print_report(build(options.data, options.out))
        if options.command == "serve" or options.serve:
            serve(options.out, options.port, not options.no_browser)
    except ValidationError as error:
        problems = error.errors(include_input=False, include_url=False)
        print("\nSTOPPED: The query file is not valid.", file=sys.stderr)
        for problem in problems:
            print(f"  {'.'.join(map(str, problem['loc']))}: {problem['msg']}", file=sys.stderr)
        return 1
    except EXPECTED_ERRORS as error:
        print(f"\nSTOPPED: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
