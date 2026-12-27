"""Step 5: the research answer, its waterfall and its stability report.

Every number passes through the disclosure guard. The answer is released first, so that if two
numbers are too close together, the guard hides the less important one.
"""

from pathlib import Path

import duckdb

from api.cohort import cohort, waterfall
from api.guard import Answered, Guard
from api.spec import CohortSpec, load_spec
from privacy.pseudonym import pseudonym

QUERIES = Path(__file__).resolve().parent.parent / "queries"
RESEARCH_QUESTION = QUERIES / "research_question.yaml"
AGE_BY_YEAR = "Age from the year of birth only"


def research_cohort(con: duckdb.DuckDBPyConnection) -> set[str]:
    return cohort(con, load_spec(RESEARCH_QUESTION))


def release_answers(
    release: duckdb.DuckDBPyConnection, staging: duckdb.DuckDBPyConnection, guard: Guard, key: bytes
) -> dict:
    """Return the answer, the waterfall and the stability report, with small groups hidden."""
    question = load_spec(RESEARCH_QUESTION)
    answer = _shown(guard, question.title, cohort(release, question))
    steps = [_shown(guard, label, cohort(release, spec)) for label, spec in waterfall(question)]

    variants = [load_spec(path) for path in sorted((QUERIES / "stability").glob("*.yaml"))]
    stability = [_shown(guard, spec.title, cohort(release, spec)) for spec in variants]
    by_year = {pseudonym(key, pid) for pid in _cohort_by_calendar_year(staging, question)}
    stability.append(_shown(guard, AGE_BY_YEAR, by_year))

    return {"answer": answer, "waterfall": steps, "stability": stability}


def remember_published(release: duckdb.DuckDBPyConnection, guard: Guard) -> None:
    """Tell an empty guard about the numbers in the report, which stay public after a reset."""
    question = load_spec(RESEARCH_QUESTION)
    variants = [load_spec(path) for path in sorted((QUERIES / "stability").glob("*.yaml"))]
    for spec in [question, *(step for _, step in waterfall(question)), *variants]:
        guard.release(spec.title, cohort(release, spec))


def _shown(guard: Guard, label: str, pids: set[str]) -> dict:
    result = guard.release(label, pids)
    if isinstance(result, Answered):
        return {"label": label, "status": "answered", "count": result.count}
    return {"label": label, "status": "refused", "rule": result.rule, "message": result.message}


def _cohort_by_calendar_year(con: duckdb.DuckDBPyConnection, spec: CohortSpec) -> set[str]:
    """Run the same query with a cruder age. It needs real dates, so it runs before shifting."""
    con.execute("""
        CREATE SCHEMA IF NOT EXISTS calendar_year;
        CREATE OR REPLACE VIEW calendar_year.medications AS
        SELECT medications.* REPLACE (year(start_date) - year(birth_date) AS age)
        FROM main.medications JOIN main.patients USING (pid);
        SET search_path = 'calendar_year,main';
    """)
    try:
        return cohort(con, spec)
    finally:
        con.execute("RESET search_path")
