"""Step 3: prove that no row was lost. Rows read = rows kept + rows rejected + rows removed."""

import duckdb

from pipeline.rules import RULES

FILES = ("patients", "conditions", "medications", "observations")


class ReconciliationError(Exception):
    """The rows read do not add up to the rows kept, rejected and removed."""


def reconcile(con: duckdb.DuckDBPyConnection, records_read: dict[str, int]) -> list[dict]:
    """Compare the record count of the CSV reader with the clean tables and the quarantine log."""
    left_out = {
        (file, action): count
        for file, action, count in con.execute("""
            SELECT file, action, count(*) FROM quarantine
            WHERE action IN ('rejected', 'removed') GROUP BY ALL
        """).fetchall()
    }
    result = []
    for file in FILES:
        kept = con.execute(f"SELECT count(*) FROM {file}").fetchall()[0][0]
        rejected = left_out.get((file, "rejected"), 0)
        removed = left_out.get((file, "removed"), 0)
        read = records_read[file]
        if read != kept + rejected + removed:
            raise ReconciliationError(
                f"{file}.csv: {read} rows read, but {kept} kept + {rejected} rejected "
                f"+ {removed} removed = {kept + rejected + removed}"
            )
        result.append(
            {"file": file, "read": read, "kept": kept, "rejected": rejected, "removed": removed}
        )
    return result


def rule_counts(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """How many rows each rule affected, per file. A rule that found nothing is listed with 0."""
    rows = con.execute("""
        SELECT file, rule, action, reason, count(*) FROM quarantine GROUP BY ALL ORDER BY file, rule
    """).fetchall()
    used = {rule for _, rule, *_ in rows}
    rows += [("any", rule, *RULES[rule], 0) for rule in sorted(RULES.keys() - used)]
    return [
        dict(zip(("file", "rule", "action", "reason", "rows"), row, strict=True)) for row in rows
    ]


def normalization_counts(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """How many kept rows were brought into one form. These are too many to log one by one."""
    counts = {
        "Timestamps reduced to one date format": """
            SELECT (SELECT count(*) FROM medications) + (SELECT count(*) FROM observations)""",
        "Drug names turned into generic names": """
            SELECT count(*) FROM medications WHERE len(ingredients) > 0""",
        "Lab results in the one standard unit of their test": """
            SELECT count(*) FROM observations WHERE value_num IS NOT NULL""",
        "Text results without a unit": """
            SELECT count(*) FROM observations WHERE value_num IS NULL AND unit IS NULL""",
        "Conditions without a stop date, kept as ongoing or unknown": """
            SELECT count(*) FROM conditions WHERE stop_date IS NULL""",
        "Medications without a stop date, kept as ongoing or unknown": """
            SELECT count(*) FROM medications WHERE stop_date IS NULL""",
    }
    return [
        {"label": label, "rows": con.execute(sql).fetchall()[0][0]} for label, sql in counts.items()
    ]
