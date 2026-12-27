"""Reconciliation: rows read = rows kept + rows rejected + rows removed, or the run stops."""

import duckdb
import pytest
from test_clean import EVERY_RULE, TODAY, load_rows

from pipeline.clean import clean
from pipeline.load import DataFolderError, load_folder
from pipeline.reconcile import ReconciliationError, reconcile, rule_counts


@pytest.fixture(scope="module")
def every_rule(tmp_path_factory):
    return load_rows(tmp_path_factory.mktemp("every_rule"), **EVERY_RULE)


def test_adds_up_when_every_kind_of_row_is_present(every_rule):
    # Counted by hand from the comments in EVERY_RULE. Repaired and flagged rows are kept.
    counted = {
        "patients": (8, 2, 5, 1),
        "conditions": (10, 6, 3, 1),
        "medications": (4, 2, 2, 0),
        "observations": (11, 8, 2, 1),
    }
    con, records = every_rule
    assert reconcile(con, records) == [
        {"file": file, "read": read, "kept": kept, "rejected": rejected, "removed": removed}
        for file, (read, kept, rejected, removed) in counted.items()
    ]


def test_empty_files_add_up(tmp_path):
    con, records = load_rows(tmp_path)
    assert {row["read"] + row["kept"] for row in reconcile(con, records)} == {0}


@pytest.mark.parametrize("file", ["patients", "conditions", "medications", "observations"])
def test_a_lost_clean_row_stops_the_run(every_rule, file):
    con, records = every_rule
    con.begin()
    con.execute(f"DELETE FROM {file} WHERE rowid = (SELECT min(rowid) FROM {file})")
    with pytest.raises(ReconciliationError, match=file):
        reconcile(con, records)
    con.rollback()


def test_a_lost_log_entry_stops_the_run(every_rule):
    con, records = every_rule
    con.begin()
    con.execute("DELETE FROM quarantine WHERE rule = 'signal_payload'")
    with pytest.raises(ReconciliationError, match="observations"):
        reconcile(con, records)
    con.rollback()


def test_rule_counts_are_per_file(every_rule):
    con, _ = every_rule
    counts = {(row["file"], row["rule"]): row["rows"] for row in rule_counts(con)}
    assert counts["conditions", "same_key_different_value"] == 2
    assert counts["patients", "exact_duplicate"] == counts["conditions", "exact_duplicate"] == 1


def test_rows_after_an_unclosed_quote_are_not_lost_silently(tmp_path):
    """One missing quote makes the CSV reader join all later lines into one long field."""
    load_rows(tmp_path, patients=[{}])
    with (tmp_path / "conditions.csv").open("a", encoding="utf-8") as target:
        target.write(
            '2020-01-01,,p1,e1,c1,"no end\n2020-01-02,,p1,e1,c2,d\n2020-01-03,,p1,e1,c3,d\n'
        )
    con = duckdb.connect()
    try:
        load_folder(con, tmp_path)
    except DataFolderError:
        return  # stopping the run is a good answer, and so is a line in the log
    clean(con, today=TODAY)
    assert con.execute("FROM quarantine WHERE file = 'conditions'").fetchall() != []
