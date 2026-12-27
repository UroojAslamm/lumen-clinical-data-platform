"""Step 3: prove that no row was lost. Rows read = rows kept + rows rejected + rows removed."""

import duckdb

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
    """How many rows each rule affected, per file."""
    rows = con.execute("""
        SELECT file, rule, action, reason, count(*) FROM quarantine GROUP BY ALL ORDER BY file, rule
    """).fetchall()
    return [
        dict(zip(("file", "rule", "action", "reason", "rows"), row, strict=True)) for row in rows
    ]
