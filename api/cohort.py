"""Turn a validated query into a set of patients.

The SQL text comes only from the constants in this file. Every value from the query is bound.
"""

import duckdb

from api.spec import CohortSpec

DRUG_MATCH = {
    "any": "list_contains(ingredients, $ingredient)",
    "single_ingredient": "ingredients = [$ingredient]",
}
LAB_OPERATOR = {">": ">", ">=": ">=", "<": "<", "<=": "<="}
LAB_TIMING = {
    "any": "",
    "after_first_drug": "AND CAST(obs_date AS DATE) > first_date",
    "same_day_or_after_first_drug": "AND CAST(obs_date AS DATE) >= first_date",
}


def cohort(con: duckdb.DuckDBPyConnection, spec: CohortSpec) -> set[str]:
    """Return the patients who meet every condition. For internal use: only counts may leave."""
    sql, values = _build(spec)
    return {pid for (pid,) in con.execute(sql, values).fetchall()}


def _build(spec: CohortSpec) -> tuple[str, dict]:
    first_drug = ""
    conditions = []
    values = {}

    if spec.diagnosis:
        conditions.append("pid IN (SELECT pid FROM conditions WHERE code = $diagnosis)")
        values["diagnosis"] = spec.diagnosis.code

    if spec.drug:
        # Every matching row on the patient's first date for this drug.
        first_drug = f"""
            WITH first_drug AS (
                SELECT pid, age, CAST(start_date AS DATE) AS first_date
                FROM medications
                WHERE {DRUG_MATCH[spec.drug.form]}
                QUALIFY first_date = MIN(first_date) OVER (PARTITION BY pid)
            )"""  # noqa: S608 - fixed text chosen from DRUG_MATCH
        conditions.append("pid IN (SELECT pid FROM first_drug)")
        values["ingredient"] = spec.drug.ingredient

    if spec.min_age_at_drug_start is not None:
        conditions.append("pid IN (SELECT pid FROM first_drug WHERE age >= $min_age)")
        values["min_age"] = spec.min_age_at_drug_start

    if spec.lab:
        join = "" if spec.lab.when == "any" else "JOIN first_drug USING (pid)"
        conditions.append(f"""pid IN (
                SELECT pid FROM observations {join}
                WHERE code = $lab
                AND value_num {LAB_OPERATOR[spec.lab.op]} CAST($lab_value AS DECIMAL(18,6))
                {LAB_TIMING[spec.lab.when]}
            )""")  # noqa: S608 - fixed text chosen from LAB_OPERATOR and LAB_TIMING
        values["lab"] = spec.lab.code
        values["lab_value"] = spec.lab.value

    where = " AND ".join(conditions)
    return f"{first_drug} SELECT pid FROM patients WHERE {where}", values  # noqa: S608


def waterfall(spec: CohortSpec) -> list[tuple[str, CohortSpec]]:
    """Add one condition at a time. The last step is the full query."""
    labels = {}
    if spec.diagnosis:
        labels["diagnosis"] = f"Diagnosis {spec.diagnosis.code}"
    if spec.drug:
        only = " as the only ingredient" if spec.drug.form == "single_ingredient" else ""
        labels["drug"] = f"Prescribed {spec.drug.ingredient}{only}"
    if spec.min_age_at_drug_start is not None:
        labels["min_age_at_drug_start"] = f"Aged {spec.min_age_at_drug_start} or over at drug start"
    if spec.lab:
        timing = {
            "any": "at any time",
            "after_first_drug": "after drug start",
            "same_day_or_after_first_drug": "on or after drug start",
        }[spec.lab.when]
        labels["lab"] = f"Lab {spec.lab.code} {spec.lab.op} {spec.lab.value} {timing}"

    steps = []
    conditions = {}
    for field, label in labels.items():
        conditions[field] = getattr(spec, field)
        steps.append((label, CohortSpec(title=spec.title, **conditions)))
    return steps
