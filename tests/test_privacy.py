"""Pseudonyms, date shifts and the release file, on a small invented staging database."""

import os
import re
import subprocess
from datetime import date, timedelta

import duckdb
import pytest

from privacy import KeyFileError, ReleaseError, build_release, load_key, pseudonym, shift_days
from privacy import release as release_module

KEY = bytes(range(32))
OTHER_KEY = bytes(range(1, 33))
UUID_SHAPE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-", re.IGNORECASE)

ADULT, LEAP, NONAGENARIAN, STOPS_AT_90, DIED_AT_90, QUIET_90, NO_EVENTS = (
    "adult",
    "leap",
    "nonagenarian",
    "stops-at-90",
    "died-at-90",
    "quiet-90",
    "no-events",
)


@pytest.fixture
def staging():
    con = duckdb.connect()
    con.execute("""
        CREATE TABLE patients (pid VARCHAR, birth_date DATE, death_date DATE, gender VARCHAR,
            race VARCHAR, ethnicity VARCHAR, marital VARCHAR);
        CREATE TABLE conditions (pid VARCHAR, start_date DATE, stop_date DATE, code VARCHAR,
            description VARCHAR, age INTEGER);
        CREATE TABLE medications (pid VARCHAR, start_date DATE, stop_date DATE, code VARCHAR,
            description VARCHAR, ingredients VARCHAR[], age INTEGER);
        CREATE TABLE observations (pid VARCHAR, obs_date DATE, code VARCHAR, description VARCHAR,
            value_num DECIMAL(18, 6), value_text VARCHAR, unit VARCHAR, age INTEGER);
        CREATE TABLE quarantine (file VARCHAR, row_number BIGINT, rule VARCHAR, action VARCHAR,
            reason VARCHAR);
        INSERT INTO patients VALUES
            ('adult', '1970-05-01', NULL, 'F', 'white', 'nonhispanic', 'M'),
            ('leap', '1960-02-29', NULL, 'M', 'black', 'nonhispanic', 'S'),
            ('nonagenarian', '1920-03-10', NULL, 'F', 'asian', 'hispanic', NULL),
            ('stops-at-90', '1925-06-15', '2015-07-01', 'F', 'white', 'hispanic', NULL),
            ('died-at-90', '1920-01-01', '2010-01-01', 'M', 'white', 'hispanic', NULL),
            ('quiet-90', '1928-01-01', NULL, 'M', 'white', 'hispanic', NULL),
            ('no-events', '1980-01-01', NULL, 'M', 'white', 'hispanic', NULL);
        INSERT INTO conditions VALUES
            ('adult', '2010-01-01', NULL, '44054006', 'Diabetes', 39),
            ('adult', '2010-01-01', '2010-01-15', '444814009', 'Sinusitis', 39),
            ('leap', '2000-02-29', '2000-03-01', '38341003', 'Hypertension', 40),
            ('nonagenarian', '2015-01-01', NULL, '38341003', 'Hypertension', 94),
            ('stops-at-90', '2015-06-01', '2015-06-20', '444814009', 'Sinusitis', 89),
            ('quiet-90', '1990-01-01', NULL, '38341003', 'Hypertension', 62);
        INSERT INTO medications VALUES
            ('adult', '2010-02-01', '2011-02-01', '860975', 'Metformin', ['metformin'], 39),
            ('nonagenarian', '2010-03-09', NULL, '860975', 'Metformin', ['metformin'], 89);
        INSERT INTO observations VALUES
            ('adult', '2010-08-01', '4548-4', 'HbA1c', 5.7, NULL, '%', 40),
            ('adult', '2020-08-01', '4548-4', 'HbA1c', 6.1, NULL, '%', 50),
            ('leap', '2004-02-29', '72166-2', 'Smoking', NULL, 'Never smoker', NULL, NULL);
        INSERT INTO quarantine VALUES
            ('patients.csv', 7, 'missing_id', 'rejected', 'The patient ID is missing.');
    """)
    return con


@pytest.fixture
def released(staging, tmp_path):
    path = tmp_path / "it's a release" / "lumen.duckdb"  # the quote must not break the SQL
    build_release(staging, path, KEY)
    with duckdb.connect(str(path), read_only=True) as con:
        yield con


def rows(con, sql, *values):
    return con.execute(sql, values).fetchall()


# Key file


def test_key_is_created_once_and_reused(tmp_path):
    path = tmp_path / "new folder" / "secret.key"
    key = load_key(path)
    assert len(key) == 32
    assert load_key(path) == key
    assert load_key(tmp_path / "other.key") != key


def test_damaged_key_is_refused_and_kept(tmp_path):
    path = tmp_path / "secret.key"
    load_key(path)
    good = path.read_text()
    flipped = ("0" if good[0] != "0" else "1") + good[1:]
    for damaged in ("", good[:40], flipped, "\0" * len(good), "é" + good[1:]):
        path.write_text(damaged, encoding="utf-8")
        with pytest.raises(KeyFileError, match="damaged"):
            load_key(path)
        assert path.read_text(encoding="utf-8") == damaged


def test_only_the_owner_can_read_the_key(tmp_path):
    path = tmp_path / "secret.key"
    load_key(path)
    if os.name == "nt":
        command = ["icacls", str(path)]
        listing = subprocess.run(command, capture_output=True, check=True).stdout  # noqa: S603
        assert listing.count(b":(") == 1  # a single access rule, and none is inherited
        assert b"(I)" not in listing
    else:
        assert path.stat().st_mode & 0o077 == 0


# Pseudonyms and shifts


def test_pseudonym_is_stable_and_depends_on_the_key():
    patient = "0f1e2d3c-1111-2222-3333-444455556666"
    result = pseudonym(KEY, patient)
    assert result == pseudonym(KEY, patient)
    assert result != pseudonym(OTHER_KEY, patient)
    assert re.fullmatch(r"P-[A-Z2-7]{20}", result)
    assert not UUID_SHAPE.search(result)


def test_100k_patients_have_no_collision_and_a_valid_shift():
    patients = [f"patient-{number}" for number in range(100_000)]
    assert len({pseudonym(KEY, patient) for patient in patients}) == len(patients)
    # With this many patients every allowed offset occurs, and nothing else does.
    assert {shift_days(KEY, patient) for patient in patients} == set(range(1, 731))


def test_shift_is_stable_and_depends_on_the_key():
    patients = [f"patient-{number}" for number in range(50)]
    shifts = [shift_days(KEY, patient) for patient in patients]
    assert shifts == [shift_days(KEY, patient) for patient in patients]
    assert shifts != [shift_days(OTHER_KEY, patient) for patient in patients]


# Release


def test_all_dates_of_a_patient_move_by_the_same_offset(staging, released):
    pid = pseudonym(KEY, ADULT)
    offset = timedelta(days=shift_days(KEY, ADULT))
    for sql in (
        "SELECT birth_date FROM patients WHERE pid = ?",
        "SELECT start_date FROM conditions WHERE pid = ? ORDER BY start_date",
        "SELECT stop_date FROM conditions WHERE pid = ? AND stop_date IS NOT NULL",
        "SELECT start_date FROM medications WHERE pid = ?",
        "SELECT stop_date FROM medications WHERE pid = ?",
        "SELECT obs_date FROM observations WHERE pid = ? ORDER BY obs_date",
    ):
        real = [day for (day,) in rows(staging, sql, ADULT)]
        assert real
        assert rows(released, sql, pid) == [(day - offset,) for day in real]


def test_order_and_intervals_of_events_are_kept(staging, released):
    sql = """
        SELECT code, obs_date - min(obs_date) OVER () FROM observations
        WHERE pid = ? ORDER BY obs_date
    """
    before = rows(staging, sql, ADULT)
    assert before == rows(released, sql, pseudonym(KEY, ADULT))
    assert before[-1][1] == 3653


def test_leap_day_birthday(released):
    offset = timedelta(days=shift_days(KEY, LEAP))
    pid = pseudonym(KEY, LEAP)
    assert rows(released, "SELECT birth_date FROM patients WHERE pid = ?", pid) == [
        (date(1960, 2, 29) - offset,)
    ]
    # The age was computed on real dates, so it is copied and not derived from shifted dates.
    assert rows(released, "SELECT age FROM conditions WHERE pid = ?", pid) == [(40,)]


def test_leap_day_patient_counts_as_90_from_28_february(staging, tmp_path):
    staging.execute("""
        INSERT INTO patients VALUES
            ('leap-90', '1920-02-29', '2010-02-28', 'F', 'white', 'hispanic', NULL),
            ('leap-89', '1920-02-29', '2010-02-27', 'F', 'white', 'hispanic', NULL)
    """)
    build_release(staging, tmp_path / "r.duckdb", KEY)
    with duckdb.connect(str(tmp_path / "r.duckdb"), read_only=True) as con:
        births = dict(rows(con, "SELECT pid, birth_date FROM patients"))
    assert births[pseudonym(KEY, "leap-90")] is None
    assert births[pseudonym(KEY, "leap-89")] is not None


def test_age_is_capped_at_90_and_a_missing_age_stays_missing(released):
    ages = "SELECT age FROM conditions WHERE pid = ?"
    assert rows(released, ages, pseudonym(KEY, NONAGENARIAN)) == [(90,)]
    missing = "SELECT age FROM observations WHERE pid = ?"
    assert rows(released, missing, pseudonym(KEY, LEAP)) == [(None,)]


def test_birth_date_is_blank_for_everyone_who_reaches_90(released):
    hidden = {pid for (pid,) in rows(released, "SELECT pid FROM patients WHERE birth_date IS NULL")}
    assert hidden == {
        pseudonym(KEY, patient) for patient in (NONAGENARIAN, STOPS_AT_90, DIED_AT_90, QUIET_90)
    }


def test_far_stop_date_hides_only_the_birth_date_of_that_patient(staging, tmp_path):
    staging.execute(
        "INSERT INTO conditions VALUES ('leap', '2001-01-01', '2099-01-01', 'c', '', 40)"
    )
    build_release(staging, tmp_path / "r.duckdb", KEY)
    with duckdb.connect(str(tmp_path / "r.duckdb"), read_only=True) as con:
        births = dict(rows(con, "SELECT pid, birth_date FROM patients"))
    assert births[pseudonym(KEY, LEAP)] is None
    assert births[pseudonym(KEY, ADULT)] is not None


def test_other_columns_and_quarantine_are_copied(staging, released):
    for sql in (
        "SELECT * FROM quarantine",
        "SELECT code, description, ingredients FROM medications ORDER BY ALL",
        "SELECT code, description, value_num, value_text, unit FROM observations ORDER BY ALL",
        "SELECT gender, race, ethnicity, marital FROM patients ORDER BY ALL",
    ):
        assert rows(staging, sql) == rows(released, sql)


def test_file_order_does_not_follow_the_source(released):
    for table in ("patients", "conditions", "medications", "observations"):
        pids = [pid for (pid,) in rows(released, f"SELECT pid FROM {table}")]
        assert pids == sorted(pids)


def test_release_file_holds_only_the_contract_tables_and_no_original_id(released):
    names = {name for (name,) in rows(released, "SELECT table_name FROM duckdb_tables()")}
    assert names == {"patients", "conditions", "medications", "observations", "quarantine"}
    pids = {pid for (pid,) in rows(released, "SELECT pid FROM patients")}
    assert pids == {
        pseudonym(KEY, patient)
        for patient in (ADULT, LEAP, NONAGENARIAN, STOPS_AT_90, DIED_AT_90, QUIET_90, NO_EVENTS)
    }


def test_build_replaces_an_old_release_and_leaves_no_map_in_staging(staging, tmp_path):
    path = tmp_path / "lumen.duckdb"
    build_release(staging, path, KEY)
    build_release(staging, path, OTHER_KEY)
    assert [file.name for file in tmp_path.iterdir()] == ["lumen.duckdb"]
    assert rows(staging, "SELECT count(*) FROM duckdb_tables() WHERE temporary") == [(0,)]


def test_record_of_an_unknown_patient_stops_the_build(staging, tmp_path):
    staging.execute("INSERT INTO conditions VALUES ('ghost', '2010-01-01', NULL, '1', 'x', 3)")
    path = tmp_path / "lumen.duckdb"
    with pytest.raises(ReleaseError) as error:
        build_release(staging, path, KEY)
    assert "ghost" not in str(error.value)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("correct", "wrong", "message"),
    [
        ("obs_date - shift", "obs_date - shift - 1", "days between"),
        ("start_date - shift, stop_date - shift", "start_date - shift, stop_date", "days between"),
        ("ELSE birth_date - shift", "ELSE birth_date - shift - 1", "moved differently"),
        ("WHEN reaches_90 THEN NULL", "WHEN false THEN NULL", "birth date is visible"),
        ("- shift", "- 0", "1 to 730"),
        ("JOIN patient_map USING (pid)", "JOIN patient_map USING (pid) LIMIT 1", "rows"),
    ],
)
def test_self_check_notices_a_broken_release(
    staging, tmp_path, monkeypatch, correct, wrong, message
):
    broken = tuple(sql.replace(correct, wrong) for sql in release_module.RELEASE_TABLES)
    if "LIMIT" in wrong:
        broken = tuple(re.sub(r"LIMIT 1\s+ORDER BY ALL", "LIMIT 1", sql) for sql in broken)
    assert broken != release_module.RELEASE_TABLES
    monkeypatch.setattr(release_module, "RELEASE_TABLES", broken)
    with pytest.raises(ReleaseError, match=message):
        build_release(staging, tmp_path / "lumen.duckdb", KEY)
    assert list(tmp_path.iterdir()) == []
