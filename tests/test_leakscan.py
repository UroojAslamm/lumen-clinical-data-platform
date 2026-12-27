"""The leak scanner must find planted identifiers without false alarms. All people are invented."""

import json

import duckdb
import pytest

from privacy import Identifiers, LeakScanError, scan, scan_text

PATIENT = "1a2b3c4d-1111-4222-8333-abcdefabcdef"
ENCOUNTER = "9f8e7d6c-1111-4222-8333-abcdefabcdef"
LEAKS = {
    "patient ID": PATIENT,
    "UUID": ENCOUNTER,
    "SSN": "999-12-3456",
    "driver licence": "S99912345",
    "passport": "X12345678X",
    "street address": "123 Kuhlman Station Apt 4",
    "coordinate": "42.338175",
    "full name": "Zelda123 Hoppe456",
    "patient name": "Hoppe456",
}


@pytest.fixture
def raw():
    con = duckdb.connect()
    con.execute("""
        CREATE TABLE raw_patients (row_number BIGINT, Id VARCHAR, SSN VARCHAR, DRIVERS VARCHAR,
            PASSPORT VARCHAR, "FIRST" VARCHAR, "LAST" VARCHAR, MAIDEN VARCHAR, ADDRESS VARCHAR,
            ZIP VARCHAR, LAT VARCHAR, LON VARCHAR, RACE VARCHAR, ETHNICITY VARCHAR,
            GENDER VARCHAR, MARITAL VARCHAR);
        CREATE TABLE raw_conditions (row_number BIGINT, PATIENT VARCHAR, ENCOUNTER VARCHAR,
            DESCRIPTION VARCHAR);
        CREATE TABLE raw_medications (row_number BIGINT, PATIENT VARCHAR, ENCOUNTER VARCHAR,
            PAYER VARCHAR, DESCRIPTION VARCHAR, REASONDESCRIPTION VARCHAR);
        CREATE TABLE raw_observations (row_number BIGINT, PATIENT VARCHAR, ENCOUNTER VARCHAR,
            DESCRIPTION VARCHAR, "VALUE" VARCHAR, UNITS VARCHAR);
    """)
    people = [
        (PATIENT, "999-12-3456", "S99912345", "X12345678X", "Zelda123", "Hoppe456", None)
        + ("123 Kuhlman Station Apt 4", "02134", "42.338175", "-71.02"),
        ("p-2", "unknown", None, "12345", "José77", "O'Connell601", "Graves12")
        + ("7 Oak", "02135", "42.1", None),
        ("p-3", None, None, None, "Mark5", "White9", "Bo3", None, None, None, None),
    ]
    for number, person in enumerate(people, 1):
        con.execute(
            "INSERT INTO raw_patients VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'white','hispanic','F','M')",
            (number, *person),
        )
    con.execute(f"""
        INSERT INTO raw_conditions VALUES (1, '{PATIENT}', '{ENCOUNTER}', 'Graves disease');
        INSERT INTO raw_medications VALUES
            (1, '{PATIENT}', 'visit-777', 'payer-888', 'Metformin 500 MG', NULL);
        INSERT INTO raw_observations VALUES
            (1, '{PATIENT}', '{ENCOUNTER}', 'Note', 'seen by Hoppe456', NULL),
            (2, '{PATIENT}', '{ENCOUNTER}', 'HbA1c', '5.7', '%');
    """)
    return con


@pytest.fixture
def identifiers(raw):
    return Identifiers.from_raw(raw)


def kinds(hits):
    return {hit.kind for hit in hits}


def save_database(path, *statements):
    with duckdb.connect(str(path)) as con:
        for statement in statements:
            con.execute(statement)
    return path


# Finding leaks


@pytest.mark.parametrize("name", ["a.csv", "a.json", "a.html", "a.js", "run.log", "notes", "a.md"])
@pytest.mark.parametrize("kind", LEAKS)
def test_planted_value_is_found_in_text_files(identifiers, tmp_path, name, kind):
    path = tmp_path / "deep" / name
    path.parent.mkdir()
    path.write_text(f'first line\n{{"x": "<b>{LEAKS[kind]}</b>"}}\n', encoding="utf-8")
    hits = scan(identifiers, [tmp_path])
    assert kind in kinds(hits)
    assert {(hit.file, hit.location) for hit in hits} == {(str(path), "line 2")}


@pytest.mark.parametrize("kind", LEAKS)
def test_planted_value_is_found_in_duckdb(identifiers, tmp_path, kind):
    path = save_database(
        tmp_path / "x.bin", f"CREATE TABLE notes AS SELECT 'see {LEAKS[kind]}.' AS remark"
    )
    found = {(hit.location, hit.kind) for hit in scan(identifiers, [path])}
    assert ("notes.remark", kind) in found


def test_lists_uuid_columns_and_other_schemas_are_searched(identifiers, tmp_path):
    path = save_database(
        tmp_path / "x.duckdb",
        "CREATE SCHEMA hidden",
        f"""CREATE TABLE hidden."odd ""table" AS
            SELECT ['ok', 'Hoppe456'] AS names, '{ENCOUNTER}'::UUID AS id, 5 AS n""",
    )
    found = {(hit.location, hit.kind) for hit in scan(identifiers, [path])}
    assert {('odd "table.names', "patient name"), ('odd "table.id', "UUID")} <= found


@pytest.mark.parametrize("kind", [kind for kind in LEAKS if kind != "patient name"])
def test_value_deleted_from_a_table_is_found_in_the_raw_bytes(identifiers, tmp_path, kind):
    value = LEAKS[kind]
    path = save_database(
        tmp_path / "x.duckdb",
        "CREATE TABLE notes AS SELECT 'remark ' || i AS remark FROM range(1000) t(i)",
        f"INSERT INTO notes VALUES ('{value}')",
        "CHECKPOINT",
        f"DELETE FROM notes WHERE remark = '{value}'",
        "CHECKPOINT",
    )
    with duckdb.connect(str(path), read_only=True) as con:
        left = con.execute("SELECT count(*) FROM notes WHERE remark = ?", [value]).fetchall()
    assert left == [(0,)]
    assert value.encode() in path.read_bytes()  # otherwise this test would prove nothing
    hits = scan(identifiers, [path])
    assert hits
    assert all(hit.location.startswith("byte ") for hit in hits)


def test_values_without_a_gap_are_found_in_binary_files(identifiers, tmp_path):
    path = tmp_path / "page.bin"
    path.write_bytes(b"\0\1abc999-12-3456999-12-3457" + PATIENT.upper().encode() * 2 + b"\0")
    assert kinds(scan(identifiers, [path])) == {"SSN", "UUID"}


def test_id_that_is_not_a_uuid_is_found(identifiers):
    assert kinds(scan_text(identifiers, "visit-777 and payer-888")) == {"record ID"}


@pytest.mark.parametrize(
    "text",
    [
        "Hoppe, Zelda",
        "ZELDA_HOPPE",
        "hoppe",
        '{"name": "Jos\\u00e9"}',
        "line\\nHoppe",
        "<td>Jos&eacute;</td>",
        "Jose",
        "/patients?name=Zelda%20Hoppe",
        "O’Connell",
        "o'connell601",
        "123 KUHLMAN STATION, Apt. 4",
        PATIENT.replace("-", ""),
        "999123456",
        "White9",
        "Mark5",
    ],
)
def test_other_spellings_are_found(identifiers, text):
    assert scan_text(identifiers, text)


def test_log_written_by_powershell_is_searched(identifiers, tmp_path):
    path = tmp_path / "run.log"
    path.write_text("patient Zelda Hoppe\n", encoding="utf-16")
    assert "full name" in kinds(scan(identifiers, [path]))


def test_line_numbers_stay_right_after_the_first_chunk(identifiers, tmp_path):
    path = tmp_path / "big.csv"
    path.write_text("nothing to see here\n" * 120_000 + "Hoppe456\n", encoding="utf-8")
    assert {hit.location for hit in scan(identifiers, [path])} == {"line 120001"}


def test_name_in_a_clinical_value_does_not_exempt_itself(identifiers):
    assert "patient name" in kinds(scan_text(identifiers, "seen by Hoppe456"))


def test_full_name_is_always_searched_for(raw):
    raw.execute(
        f"INSERT INTO raw_observations VALUES (3, '{PATIENT}', NULL, '', 'Zelda Hoppe', '')"
    )
    identifiers = Identifiers.from_raw(raw)
    assert "full name" in kinds(scan_text(identifiers, "seen by Zelda Hoppe"))
    assert kinds(scan_text(identifiers, "Mark White, White Mark")) == {"full name"}


# No false alarms


def test_clean_text_gives_no_hits(identifiers):
    text = """Graves disease, white, hispanic. Mark the box. ZIP 02134, count 12345, 42.1 and 7.
    Bo is short. Hoppes and Zeldas are other words. P-ABCDEFGHIJKLMNOPQRST unknown 2010-01-01"""
    assert scan_text(identifiers, text) == []


def test_skipped_names_are_counted(identifiers):
    # "Graves" is a clinical word, "Mark" and "White" are common, and "Bo" is too short.
    assert identifiers.skipped_names == 4


def test_clean_database_gives_no_hits(identifiers, tmp_path):
    path = save_database(
        tmp_path / "x.duckdb",
        """CREATE TABLE conditions AS
            SELECT 'P-' || upper(substr(md5(i::VARCHAR), 1, 20)) AS pid, 'Graves disease' AS d,
                DATE '2010-01-01' + i::INTEGER AS day
            FROM range(5000) t(i)""",
    )
    assert scan(identifiers, [path]) == []


def test_vendor_files_are_searched_for_everything_but_single_names(identifiers, tmp_path):
    vendor = tmp_path / "web" / "vendor"
    vendor.mkdir(parents=True)
    (vendor / "three.module.js").write_text("// thanks to Hoppe\n")
    assert scan(identifiers, [tmp_path / "web"]) == []
    (vendor / "three.module.js").write_text("// 999-12-3456\n")
    assert kinds(scan(identifiers, [tmp_path / "web"])) == {"SSN"}


def test_hand_written_files_may_contain_a_surname(identifiers, tmp_path):
    path = tmp_path / "index.html"
    path.write_text("<p>The Hoppe method</p>")
    assert kinds(scan(identifiers, [path])) == {"patient name"}
    assert scan(identifiers, [path], single_names=False) == []


@pytest.mark.parametrize("kind", [kind for kind in LEAKS if kind != "patient name"])
@pytest.mark.parametrize("name", ["index.html", "notes.md"])
def test_other_identifiers_are_still_found_without_single_names(identifiers, tmp_path, name, kind):
    (tmp_path / name).write_text(f"<p>{LEAKS[kind]}</p>")
    assert kind in kinds(scan(identifiers, [tmp_path], single_names=False))


def test_empty_folder_is_clean_without_single_names_but_a_missing_one_is_not(identifiers, tmp_path):
    assert scan(identifiers, [tmp_path], single_names=False) == []
    with pytest.raises(LeakScanError):
        scan(identifiers, [tmp_path / "missing"], single_names=False)


# Safe behavior


def test_hits_and_identifiers_never_show_a_value(identifiers, tmp_path):
    path = tmp_path / "a.json"
    path.write_text(json.dumps(LEAKS), encoding="utf-8")
    shown = repr(scan(identifiers, [path])) + repr(identifiers)
    for value in (*LEAKS.values(), "Zelda", "Hoppe", "Kuhlman"):
        assert value.casefold() not in shown.casefold()


def test_a_scan_that_sees_nothing_is_an_error(identifiers, tmp_path):
    with pytest.raises(LeakScanError):
        scan(identifiers, [tmp_path / "missing.csv"])
    with pytest.raises(LeakScanError):
        scan(identifiers, [tmp_path])


def test_hits_per_file_are_limited(identifiers, tmp_path):
    path = tmp_path / "a.csv"
    path.write_text("Hoppe456\n" * 1000)
    assert len(scan(identifiers, [path])) == 100
