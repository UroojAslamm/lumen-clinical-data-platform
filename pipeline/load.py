"""Step 1: read the four CSV files into text tables, without interpreting any value.

Python's csv module reads each record, because it reports exactly which records are
malformed. Well-formed records go to a tidy temporary file with their record number, and
DuckDB loads that file in one fast step. Malformed records go to `raw_malformed`, so the
cleaning step can log them. Nothing is dropped silently.
"""

import csv
import tempfile
from collections.abc import Iterator
from pathlib import Path

import duckdb

REQUIRED_COLUMNS = {
    "patients": (
        "Id BIRTHDATE DEATHDATE SSN DRIVERS PASSPORT PREFIX FIRST LAST SUFFIX MAIDEN MARITAL RACE "
        "ETHNICITY GENDER BIRTHPLACE ADDRESS CITY STATE COUNTY ZIP LAT LON"
    ).split(),
    "conditions": "START STOP PATIENT ENCOUNTER CODE DESCRIPTION".split(),
    "medications": "START STOP PATIENT PAYER ENCOUNTER CODE DESCRIPTION REASONDESCRIPTION".split(),
    "observations": "DATE PATIENT ENCOUNTER CODE DESCRIPTION VALUE UNITS TYPE".split(),
}

csv.field_size_limit(10_000_000)


class DataFolderError(Exception):
    """The folder does not have the expected layout."""


def load_folder(con: duckdb.DuckDBPyConnection, folder: Path) -> dict[str, int]:
    """Create one raw_<file> text table per CSV file. Return the number of records read."""
    paths = {name: Path(folder) / f"{name}.csv" for name in REQUIRED_COLUMNS}
    missing = [path.name for path in paths.values() if not path.is_file()]
    if missing:
        raise DataFolderError(f"Missing in the data folder: {', '.join(missing)}")

    con.execute("CREATE OR REPLACE TABLE raw_malformed (file VARCHAR, row_number BIGINT)")
    return {name: _load_file(con, name, path) for name, path in paths.items()}


def _load_file(con: duckdb.DuckDBPyConnection, name: str, path: Path) -> int:
    malformed: list[int] = []

    with tempfile.TemporaryDirectory(prefix="lumen-") as temp:
        tidy = Path(temp) / f"{name}.csv"
        with (
            path.open(encoding="utf-8-sig", errors="replace", newline="") as source,
            tidy.open("w", encoding="utf-8", newline="", buffering=1024 * 1024) as target,
        ):
            reader = csv.reader(line.replace("\0", "") for line in source)
            header = _read_header(reader, name, path)
            rows = _numbered_rows(reader, len(header), malformed)
            csv.writer(target, lineterminator="\n").writerows(rows)
        _create_table(con, f"raw_{name}", header, tidy)

    if malformed:
        con.executemany("INSERT INTO raw_malformed VALUES (?, ?)", [(name, n) for n in malformed])
    return _count(con, f"raw_{name}") + len(malformed)


def _read_header(reader: Iterator[list[str]], name: str, path: Path) -> list[str]:
    header = [column.strip() for column in next(reader, [])]
    missing = [column for column in REQUIRED_COLUMNS[name] if column not in header]
    if missing:
        raise DataFolderError(f"{path.name} has no column named: {', '.join(missing)}")
    if len(set(header)) != len(header):
        raise DataFolderError(f"{path.name} has two columns with the same name")
    return header


def _numbered_rows(
    reader: Iterator[list[str]], width: int, malformed: list[int]
) -> Iterator[list[str | int]]:
    """Number the records from 1. An empty line is not a record. Malformed ones are set aside."""
    for number, row in enumerate(filter(None, reader), start=1):
        if len(row) == width:
            yield [number, *row]
        else:
            malformed.append(number)


def _count(con: duckdb.DuckDBPyConnection, table: str) -> int:
    return con.execute(f"SELECT count(*) FROM {table}").fetchall()[0][0]


def _create_table(
    con: duckdb.DuckDBPyConnection, table: str, header: list[str], tidy: Path
) -> None:
    """Load the tidy file. Every column is text except row_number, and an empty field is NULL."""
    columns = {"row_number": "BIGINT"} | dict.fromkeys(header, "VARCHAR")
    con.execute(
        f"""
        CREATE OR REPLACE TABLE {table} AS
        SELECT * FROM read_csv(
            $path, columns = $columns, header = false, auto_detect = false,
            delim = ',', quote = '"', escape = '"', nullstr = '', new_line = '\\n',
            max_line_size = 20000000
        )
        """,
        {"path": str(tidy), "columns": columns},
    )
