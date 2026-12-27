"""Reading the CSV files: every record is counted, and malformed ones are remembered."""

import duckdb
import pytest

from pipeline.load import REQUIRED_COLUMNS, DataFolderError, load_folder


@pytest.fixture
def folder(tmp_path):
    for name, columns in REQUIRED_COLUMNS.items():
        (tmp_path / f"{name}.csv").write_text(",".join(columns) + "\n", encoding="utf-8")
    return tmp_path


def conditions(folder, *lines):
    header = ",".join(REQUIRED_COLUMNS["conditions"])
    (folder / "conditions.csv").write_bytes("\n".join([header, *lines]).encode())


def load(folder):
    con = duckdb.connect()
    return con, load_folder(con, folder)


def test_values_stay_exactly_as_written(folder):
    conditions(folder, '2020-01-01,,p1,e1,0044,"Pain, ""severe""  at rest"')
    con, records = load(folder)
    assert records["conditions"] == 1
    row = con.execute("SELECT row_number, STOP, CODE, DESCRIPTION FROM raw_conditions").fetchall()
    assert row == [(1, None, "0044", 'Pain, "severe"  at rest')]


def test_malformed_records_are_counted_and_keep_their_number(folder):
    conditions(folder, "2020-01-01,,p1,e1,1,A", "too,short", "", "2020-01-02,,p1,e1,1,A,extra")
    con, records = load(folder)
    assert records["conditions"] == 3
    assert con.execute("SELECT * FROM raw_malformed ORDER BY 2").fetchall() == [
        ("conditions", 2),
        ("conditions", 3),
    ]


def test_an_unclosed_quote_spoils_only_its_own_line(folder):
    conditions(folder, '2020-01-01,,p1,e1,1,"no end', "2020-01-02,,p2,e1,1,A", '2020-01-03,,p3,"')
    con, records = load(folder)
    assert records["conditions"] == 3
    assert con.execute("SELECT PATIENT FROM raw_conditions").fetchall() == [("p2",)]
    assert con.execute("SELECT count(*) FROM raw_malformed").fetchall() == [(2,)]


def test_byte_order_mark_and_bad_bytes_do_not_stop_the_run(folder):
    header = ",".join(REQUIRED_COLUMNS["conditions"]).encode()
    body = b"\xef\xbb\xbf" + header + b"\r\n2020-01-01,,p1,e1,1,caf\xe9\x00\r\n"
    (folder / "conditions.csv").write_bytes(body)
    con, records = load(folder)
    assert records["conditions"] == 1
    assert con.execute("SELECT PATIENT FROM raw_conditions").fetchall() == [("p1",)]


def test_empty_files_are_valid(folder):
    _, records = load(folder)
    assert set(records.values()) == {0}


def test_missing_file_is_named(folder):
    (folder / "patients.csv").unlink()
    with pytest.raises(DataFolderError, match="patients.csv"):
        load(folder)


def test_missing_column_is_named(folder):
    (folder / "observations.csv").write_text("DATE,PATIENT\n", encoding="utf-8")
    with pytest.raises(DataFolderError, match="VALUE"):
        load(folder)
