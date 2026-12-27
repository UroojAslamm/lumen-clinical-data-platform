"""Step 2: turn the raw text tables into clean, typed tables and log every decision.

Each file is handled the same way:
1. `checked_<file>` parses every row and finds the first rule that the row breaks.
2. Rows that break a rule go to `quarantine`. All other rows go to the clean table.
3. Repairs and flags on kept rows are added to `quarantine` as well.

The function works on any connection, so tests and the red team use the same code.
"""

from datetime import date
from pathlib import Path

import duckdb

from pipeline.drugs import ingredients
from pipeline.rules import RULES

REFERENCE = Path(__file__).parent / "reference"

# A result longer than this is an ECG image or waveform. The longest real text is far shorter.
LONGEST_RESULT = 1000


def clean(con: duckdb.DuckDBPyConnection, today: date) -> None:
    """Create patients, conditions, medications, observations and quarantine."""
    _prepare(con, today)
    _clean_patients(con)
    _clean_conditions(con)
    _clean_medications(con)
    _clean_observations(con)


def _prepare(con: duckdb.DuckDBPyConnection, today: date) -> None:
    con.execute("""
        -- Blank and padded fields become NULL or trimmed text.
        CREATE OR REPLACE TEMP MACRO tidy(value) AS nullif(trim(value, ' \t\r\n'), '');

        -- Plain numbers only. A cast alone would also read 1_0 as 10.
        CREATE OR REPLACE TEMP MACRO to_number(value) AS
            CASE WHEN regexp_full_match(tidy(value), '[+-]?[0-9]*[.]?[0-9]+([eE][+-]?[0-9]+)?')
                 THEN try_cast(tidy(value) AS DECIMAL(18, 6)) END;

        -- Some files write a missing unit as the word null.
        CREATE OR REPLACE TEMP MACRO to_unit(value) AS
            CASE WHEN lower(tidy(value)) <> 'null' THEN tidy(value) END;

        -- The calendar date exactly as written. A time after it is ignored, never converted.
        CREATE OR REPLACE TEMP MACRO to_day(value) AS
            CASE WHEN regexp_full_match(tidy(value), '[0-9]{4}-[0-9]{2}-[0-9]{2}([T ][0-9:.Z+-]+)?')
                 THEN try_cast(left(tidy(value), 10) AS DATE) END;

        -- Completed years. Someone born on 29 February has a birthday on 1 March in other years.
        CREATE OR REPLACE TEMP MACRO age_on(birth, day) AS
            year(day) - year(birth)
            - CASE WHEN (month(day), day(day)) < (month(birth), day(birth)) THEN 1 ELSE 0 END;

        CREATE OR REPLACE TABLE quarantine (
            file VARCHAR, row_number BIGINT, rule VARCHAR, action VARCHAR, reason VARCHAR
        );
        CREATE OR REPLACE TEMP TABLE rules (rule VARCHAR, action VARCHAR, reason VARCHAR);
    """)
    con.executemany("INSERT INTO rules VALUES (?, ?, ?)", [(k, *v) for k, v in RULES.items()])
    con.execute("CREATE OR REPLACE TEMP TABLE run AS SELECT ?::DATE AS today", [today])
    for name in ("canonical_units", "unit_rules", "value_limits", "withheld_tests"):
        con.execute(
            f"CREATE OR REPLACE TEMP TABLE {name} AS "
            "SELECT * FROM read_csv(?, header = true, all_varchar = true)",
            [str(REFERENCE / f"{name}.csv")],
        )
    _log(con, "raw_malformed", "file", "'malformed_row'")


def _clean_patients(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE checked AS
        WITH parsed AS (
            SELECT *, {_copy_number(con, "raw_patients")} AS copy,
                   tidy(Id) AS pid, to_day(BIRTHDATE) AS birth_date, to_day(DEATHDATE) AS died
            FROM raw_patients
        ), first_check AS (
            SELECT *, CASE
                WHEN copy > 1 THEN 'exact_duplicate'
                WHEN pid IS NULL OR tidy(BIRTHDATE) IS NULL THEN 'missing_required'
                WHEN birth_date IS NULL THEN 'bad_date'
                WHEN birth_date > today THEN 'future_date'
            END AS failed
            FROM parsed, run
        )
        SELECT *,
            died BETWEEN birth_date AND today AS death_is_possible,
            CASE
                WHEN failed IS NOT NULL THEN failed
                WHEN row_number() OVER (PARTITION BY pid, failed ORDER BY row_number) > 1
                THEN 'conflicting_patient'
            END AS problem
        FROM first_check
    """)
    _log(con, "checked", "'patients'", "problem", "problem IS NOT NULL")
    _log(
        con,
        "checked",
        "'patients'",
        "'bad_death_date'",
        "problem IS NULL AND tidy(DEATHDATE) IS NOT NULL AND death_is_possible IS NOT TRUE",
    )
    con.execute("""
        CREATE OR REPLACE TABLE patients AS
        SELECT pid, birth_date, CASE WHEN death_is_possible THEN died END AS death_date,
               tidy(GENDER) AS gender
        FROM checked WHERE problem IS NULL
    """)


def _check_events(
    con: duckdb.DuckDBPyConnection,
    file: str,
    day: str,
    parsed_columns: str = "",
    extra_columns: str = "",
    extra_joins: str = "",
    extra_checks: str = "",
) -> None:
    """Create `checked` for one event file and log the rows that break a rule."""
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE checked AS
        WITH parsed AS (
            SELECT raw.*, tidy(PATIENT) AS pid, tidy(raw.CODE) AS clean_code, to_day({day}) AS day
                   {extra_columns}
            FROM (
                SELECT *, {_copy_number(con, f"raw_{file}")} AS copy {parsed_columns}
                FROM raw_{file}
            ) AS raw {extra_joins}
        )
        SELECT parsed.*, birth_date, death_date, CASE
            WHEN copy > 1 THEN 'exact_duplicate'
            WHEN pid IS NULL OR clean_code IS NULL OR tidy({day}) IS NULL THEN 'missing_required'
            WHEN birth_date IS NULL AND pid IN (SELECT tidy(Id) FROM raw_patients
                                                WHERE tidy(Id) IS NOT NULL) THEN 'patient_rejected'
            WHEN birth_date IS NULL THEN 'unknown_patient'
            WHEN day IS NULL THEN 'bad_date'
            WHEN day > today THEN 'future_date'
            WHEN day < birth_date THEN 'before_birth'
            {extra_checks}
        END AS problem
        FROM parsed CROSS JOIN run LEFT JOIN patients USING (pid)
    """)
    _log(con, "checked", f"'{file}'", "problem", "problem IS NOT NULL")
    _flag(con, file, "after_death", "day > death_date")


def _check_stop_dates(con: duckdb.DuckDBPyConnection, file: str) -> None:
    _flag(con, file, "bad_stop_date", "tidy(STOP) IS NOT NULL AND to_day(STOP) IS NULL")
    _flag(con, file, "stop_before_start", "to_day(STOP) < day")
    _flag(con, file, "future_stop", "to_day(STOP) > (SELECT today FROM run)")


def _clean_conditions(con: duckdb.DuckDBPyConnection) -> None:
    _check_events(con, "conditions", day="START")
    _check_stop_dates(con, "conditions")
    _flag_conflicts(con, "conditions", "pid, tidy(START), clean_code")
    con.execute("""
        CREATE OR REPLACE TABLE conditions AS
        SELECT pid, day AS start_date,
               CASE WHEN to_day(STOP) >= day THEN to_day(STOP) END AS stop_date,
               clean_code AS code, tidy(DESCRIPTION) AS description, age_on(birth_date, day) AS age
        FROM checked WHERE problem IS NULL
    """)


def _clean_medications(con: duckdb.DuckDBPyConnection) -> None:
    names = con.execute("SELECT DISTINCT coalesce(DESCRIPTION, '') FROM raw_medications").fetchall()
    con.execute("CREATE OR REPLACE TEMP TABLE drug_names (name VARCHAR, ingredients VARCHAR[])")
    if names:
        con.executemany(
            "INSERT INTO drug_names VALUES (?, ?)",
            [(name, list(ingredients(name))) for (name,) in names],
        )

    _check_events(
        con,
        "medications",
        day="START",
        extra_columns=", drug_names.ingredients",
        extra_joins="LEFT JOIN drug_names ON drug_names.name = coalesce(raw.DESCRIPTION, '')",
    )
    _check_stop_dates(con, "medications")
    _flag_conflicts(con, "medications", "pid, tidy(START), clean_code")
    _flag(con, "medications", "no_generic_name", "len(ingredients) = 0")
    con.execute("""
        CREATE OR REPLACE TABLE medications AS
        SELECT pid, day AS start_date,
               CASE WHEN to_day(STOP) >= day THEN to_day(STOP) END AS stop_date,
               clean_code AS code, tidy(DESCRIPTION) AS description, ingredients,
               age_on(birth_date, day) AS age
        FROM checked WHERE problem IS NULL
    """)


def _clean_observations(con: duckdb.DuckDBPyConnection) -> None:
    """Give each test one unit. `amount` is the value as written, `result` is the standard value."""
    con.execute("""
        CREATE OR REPLACE TEMP TABLE conversions AS
        SELECT code, lower(from_unit) AS from_unit, rule AS unit_rule,
               coalesce(min_value::DECIMAL(18, 6), -1e11) AS min_value,
               coalesce(max_value::DECIMAL(18, 6), 1e11) AS max_value,
               slope::DECIMAL(18, 10) AS slope, intercept::DECIMAL(18, 10) AS intercept
        FROM unit_rules;

        -- One unit per test. A test that is not in our table gets its most common unit in the file.
        CREATE OR REPLACE TEMP TABLE standard_units AS
        SELECT code, unit, true AS in_table FROM canonical_units
        UNION ALL
        SELECT tidy(CODE), mode(to_unit(UNITS) ORDER BY to_unit(UNITS)), false
        FROM raw_observations
        WHERE to_number(VALUE) IS NOT NULL
          AND tidy(CODE) NOT IN (SELECT code FROM canonical_units)
        GROUP BY tidy(CODE)
    """)
    _check_events(
        con,
        "observations",
        day="DATE",
        parsed_columns=", to_number(VALUE) AS amount, lower(to_unit(UNITS)) AS written_unit",
        extra_columns="""
            , standard.unit AS standard_unit
            , standard.in_table
            , conversions.unit_rule
            , CASE
                WHEN unit_rule IS NOT NULL
                THEN try_cast(amount::DECIMAL(28, 6) * slope + intercept AS DECIMAL(18, 6))
                WHEN standard_unit IS NULL OR written_unit = lower(standard_unit) THEN amount
              END AS result
            , limits.reject_below::DOUBLE AS reject_below
            , limits.reject_above::DOUBLE AS reject_above
            , limits.flag_below::DOUBLE AS flag_below
            , limits.flag_above::DOUBLE AS flag_above
        """,
        extra_joins="""
            LEFT JOIN standard_units AS standard ON standard.code = tidy(raw.CODE)
            LEFT JOIN value_limits AS limits ON limits.code = tidy(raw.CODE)
            LEFT JOIN conversions
                ON conversions.code = tidy(raw.CODE)
                AND conversions.from_unit = raw.written_unit
                AND raw.amount >= conversions.min_value
                AND raw.amount < conversions.max_value
        """,
        extra_checks=f"""
            WHEN clean_code IN (SELECT code FROM withheld_tests) THEN 'withheld_result'
            WHEN length(tidy(VALUE)) > {LONGEST_RESULT} THEN 'signal_payload'
            WHEN amount IS NOT NULL AND result IS NULL THEN 'unknown_unit'
            WHEN result < reject_below OR result > reject_above THEN 'impossible_value'
        """,
    )
    _log(con, "checked", "'observations'", "unit_rule", "problem IS NULL AND unit_rule IS NOT NULL")
    _flag(con, "observations", "unusual_value", "result < flag_below OR result > flag_above")
    _flag(con, "observations", "blank_value", "tidy(VALUE) IS NULL")
    _flag(
        con,
        "observations",
        "not_a_number",
        "amount IS NULL AND tidy(VALUE) IS NOT NULL AND lower(tidy(TYPE)) = 'numeric'",
    )
    _flag(
        con,
        "observations",
        "unit_not_in_table",
        "amount IS NOT NULL AND NOT in_table",
    )
    _flag_conflicts(
        con, "observations", "pid, tidy(DATE), ENCOUNTER, clean_code, DESCRIPTION, UNITS", "amount"
    )
    con.execute("""
        CREATE OR REPLACE TABLE observations AS
        SELECT pid, day AS obs_date, clean_code AS code, tidy(DESCRIPTION) AS description,
               result AS value_num, CASE WHEN amount IS NULL THEN tidy(VALUE) END AS value_text,
               CASE WHEN amount IS NULL THEN to_unit(UNITS)
                    ELSE coalesce(standard_unit, to_unit(UNITS)) END AS unit,
               age_on(birth_date, day) AS age
        FROM checked WHERE problem IS NULL
    """)


def _copy_number(con: duckdb.DuckDBPyConnection, table: str) -> str:
    """SQL that numbers identical rows 1, 2, 3... Every column must match, blanks included."""
    columns = [name for (name, *_) in con.execute(f"DESCRIBE {table}").fetchall()]
    listed = ", ".join('"' + c.replace('"', '""') + '"' for c in columns if c != "row_number")
    return f"row_number() OVER (PARTITION BY {listed} ORDER BY row_number)"


def _log(
    con: duckdb.DuckDBPyConnection, table: str, file: str, rule: str, where: str = "true"
) -> None:
    """Copy file, row number, rule, action and reason to quarantine. Never a value."""
    con.execute(f"""
        INSERT INTO quarantine
        SELECT found.file, found.row_number, rule, rules.action, rules.reason
        FROM (SELECT {file} AS file, row_number, {rule} AS rule FROM {table} WHERE {where}) AS found
        JOIN rules USING (rule)
    """)


def _flag(con: duckdb.DuckDBPyConnection, file: str, rule: str, where: str) -> None:
    """Log a repair or a flag on rows that are kept."""
    _log(con, "checked", f"'{file}'", f"'{rule}'", f"problem IS NULL AND ({where})")


def _flag_conflicts(
    con: duckdb.DuckDBPyConnection, file: str, key: str, only_if: str = "row_number"
) -> None:
    """Flag kept rows that share a key. Exact copies are already gone, so their content differs."""
    _flag(
        con,
        file,
        "same_key_different_value",
        f"""row_number IN (
            SELECT row_number FROM checked WHERE problem IS NULL AND {only_if} IS NOT NULL
            QUALIFY count(*) OVER (PARTITION BY {key}) > 1
        )""",
    )
