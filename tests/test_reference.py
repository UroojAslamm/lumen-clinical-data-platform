"""The reference tables, checked against numbers worked out by hand.

Expected values come from molar masses, unit definitions and published tables, never from the CSV
files. A wrong factor, limit or unit in pipeline/reference therefore fails a test here.
"""

import csv
from decimal import Decimal
from itertools import combinations

import pytest
from test_clean import labs

from pipeline.clean import REFERENCE
from pipeline.rules import RULES

GLUCOSE = "2339-0", "2345-7"
CREATININE = "38483-4", "2160-0"
SODIUM = "2947-0", "2951-2"
POTASSIUM = "6298-4", "2823-3"
A1C, CHOLESTEROL, HDL, LDL = "4548-4", "2093-3", "2085-9", "18262-6"
TRIGLYCERIDES, HEMOGLOBIN, PROTEIN, GLOBULIN = "2571-8", "718-7", "2885-2", "10834-0"
WEIGHT, HEIGHT, TEMPERATURE, HEART_RATE = "29463-7", "8302-2", "8310-5", "8867-4"
SYSTOLIC, DIASTOLIC = "8480-6", "8462-4"
ALT, AST, ALP, EGFR = "1742-6", "1920-8", "6768-6", "33914-3"

STANDARD_UNITS = {
    **dict.fromkeys([*GLUCOSE, *CREATININE, CHOLESTEROL, HDL, LDL, TRIGLYCERIDES], "mg/dL"),
    **dict.fromkeys([*SODIUM, *POTASSIUM], "mmol/L"),
    **dict.fromkeys([SYSTOLIC, DIASTOLIC], "mm[Hg]"),
    A1C: "%",
    HEMOGLOBIN: "g/dL",
    WEIGHT: "kg",
    HEIGHT: "cm",
    TEMPERATURE: "Cel",
    HEART_RATE: "/min",
}

# (code, value and unit as written, expected value, expected unit, expected rule)
EXAMPLES = [
    # Published pairs: 53 mmol/mol is 7.0 %, and 10.0 % is 10.93 x 10 - 23.5 = 85.8 mmol/mol.
    (A1C, "53", "mmol/mol", 7.0, "%", "unit_converted"),
    (A1C, "85.8", "mmol/mol", 10.0, "%", "unit_converted"),
    # Glucose C6H12O6 is 180.156 g/mol: 5.5 x 18.0156 = 99.09.
    *((code, "5.5", "mmol/L", 99.09, "mg/dL", "unit_converted") for code in GLUCOSE),
    # Cholesterol C27H46O is 386.65 g/mol: 5 x 38.665, 1.5 x 38.665 and 3 x 38.665.
    (CHOLESTEROL, "5", "mmol/L", 193.3, "mg/dL", "unit_converted"),
    (HDL, "1.5", "mmol/L", 58.0, "mg/dL", "unit_converted"),
    (LDL, "3", "mmol/L", 116.0, "mg/dL", "unit_converted"),
    # Triolein C57H104O6, the usual reference fat, is 885.4 g/mol: 2 x 88.54 = 177.1.
    (TRIGLYCERIDES, "2", "mmol/L", 177.1, "mg/dL", "unit_converted"),
    # Creatinine C4H7N3O is 113.12 g/mol, so 88.4 umol/L is 1.000 mg/dL.
    *((code, "88.4", "umol/L", 1.0, "mg/dL", "unit_converted") for code in CREATININE),
    # 1 L is 10 dL.
    (HEMOGLOBIN, "140", "g/L", 14.0, "g/dL", "unit_converted"),
    # 1 pound is 0.45359237 kg, and 1 inch is 2.54 cm. Both are exact.
    (WEIGHT, "150", "[lb_av]", 68.04, "kg", "unit_converted"),
    (HEIGHT, "70", "[in_i]", 177.8, "cm", "unit_converted"),
    # (F - 32) x 5 / 9.
    (TEMPERATURE, "98.6", "[degF]", 37.0, "Cel", "unit_converted"),
    (TEMPERATURE, "104", "[degF]", 40.0, "Cel", "unit_converted"),
    # The same unit under another name.
    (ALT, "30", "[iU]/L", 30, "U/L", "unit_spelling"),
    (AST, "25", "[iU]/L", 25, "U/L", "unit_spelling"),
    (ALP, "80", "[iU]/L", 80, "U/L", "unit_spelling"),
    (EGFR, "90", "mL/min", 90, "mL/min/{1.73_m2}", "unit_spelling"),
    # Normal total protein is 6 to 8 g/dL, which is 60 to 80 g/L. Normal globulin is 2 to 3.5 g/dL.
    (PROTEIN, "70", "g/dL", 7.0, "g/dL", "unit_mislabelled"),
    (PROTEIN, "20", "g/dL", 2.0, "g/dL", "unit_mislabelled"),
    (PROTEIN, "70", "g/L", 7.0, "g/dL", "unit_converted"),
    (GLOBULIN, "3", "g/L", 3.0, "g/dL", "unit_mislabelled"),
    (GLOBULIN, "9.99", "g/L", 9.99, "g/dL", "unit_mislabelled"),
    (GLOBULIN, "28", "g/L", 2.8, "g/dL", "unit_converted"),
    (GLOBULIN, "10", "g/L", 1.0, "g/dL", "unit_converted"),
]

# Code: (reject below, flag below, flag above, reject above) in the standard unit.
LIMITS = {
    A1C: ("0.1", "4", "20", "25"),
    **dict.fromkeys(CREATININE, ("0", None, "30", "200")),
    **dict.fromkeys(GLUCOSE, ("0", "30", "1000", "3000")),
    WEIGHT: ("0.1", None, "300", "700"),
    HEIGHT: ("10", None, "220", "280"),
    TEMPERATURE: ("10", "34", "42", "50"),
    SYSTOLIC: ("0", "60", "250", "400"),
    DIASTOLIC: ("0", "30", "150", "300"),
    HEART_RATE: ("0", "30", "220", "400"),
}
LIMIT_COLUMNS = ("reject_below", "flag_below", "flag_above", "reject_above")
STEP = Decimal("0.01")


def table(name):
    with (REFERENCE / f"{name}.csv").open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def codes(name):
    return [row["code"] for row in table(name)]


def number(text):
    """The number in a cell. A blank is None, and text or infinity is an error."""
    if not text:
        return None
    value = Decimal(text)
    assert value.is_finite()
    return value


def value_range(row):
    """The values a unit rule applies to: from the first number up to, not including, the last."""
    low, high = number(row["min_value"]), number(row["max_value"])
    return (
        Decimal("-Infinity") if low is None else low,
        Decimal("Infinity") if high is None else high,
    )


# --- Conversions ----------------------------------------------------------------------------


def test_every_conversion_gives_the_value_worked_out_by_hand(tmp_path):
    found = labs(tmp_path, *[example[:3] for example in EXAMPLES])
    wrong = [
        (example, got)
        for example, got in zip(EXAMPLES, found, strict=True)
        if got[1:] != example[4:] or float(got[0]) != pytest.approx(example[3], rel=1e-3)
    ]
    assert wrong == []


def test_every_unit_rule_has_an_example():
    def has_example(row):
        low, high = value_range(row)
        return any(
            code == row["code"]
            and unit.lower() == row["from_unit"].lower()
            and low <= Decimal(value) < high
            for code, value, unit, *_ in EXAMPLES
        )

    assert [row for row in table("unit_rules") if not has_example(row)] == []


# --- Limits ---------------------------------------------------------------------------------


def test_limits_are_the_ones_written_here():
    found = {
        row["code"]: tuple(number(row[column]) for column in LIMIT_COLUMNS)
        for row in table("value_limits")
    }
    assert found == {code: tuple(number(limit) for limit in row) for code, row in LIMITS.items()}


def test_values_on_both_sides_of_every_limit(tmp_path):
    """A value equal to a limit is inside it."""
    cases, expected = [], []

    def check(code, value, *rule):
        unit = STANDARD_UNITS[code]
        cases.append((code, str(value), unit))
        expected.append(rule if rule == ("impossible_value",) else (value, unit, *rule))

    for code, limits in LIMITS.items():
        reject_below, flag_below, flag_above, reject_above = map(number, limits)
        for reject, flag, outward in (
            (reject_below, flag_below, -STEP),
            (reject_above, flag_above, STEP),
        ):
            check(code, reject + outward, "impossible_value")
            if flag is None:
                check(code, reject)
            else:
                check(code, reject, "unusual_value")
                check(code, flag + outward, "unusual_value")
                check(code, flag)

    found = labs(tmp_path, *cases)
    wrong = [row for row in zip(cases, expected, found, strict=True) if row[1] != row[2]]
    assert wrong == []


# --- Table format ---------------------------------------------------------------------------


def test_common_labs_have_the_expected_standard_unit():
    units = {row["code"]: row["unit"] for row in table("canonical_units")}
    assert {code: units.get(code) for code in STANDARD_UNITS} == STANDARD_UNITS


@pytest.mark.parametrize("name", ["canonical_units", "value_limits", "withheld_tests"])
def test_each_code_is_listed_once(name):
    """A second row for a code would give it two units, or count its results twice."""
    listed = codes(name)
    assert sorted(listed) == sorted(set(listed))
    assert all(code and code == code.strip() for code in listed)


def test_every_standard_unit_is_filled_in():
    assert [row for row in table("canonical_units") if not row["unit"].strip()] == []


@pytest.mark.parametrize("name", ["unit_rules", "value_limits"])
def test_codes_have_a_standard_unit(name):
    assert set(codes(name)) - set(codes("canonical_units")) == set()


def test_unit_rules_use_known_rule_names():
    assert {row["rule"] for row in table("unit_rules")} - set(RULES) == set()


def test_numbers_in_unit_rules_parse():
    for row in table("unit_rules"):
        assert number(row["slope"]) > 0, row
        assert number(row["intercept"]) is not None, row
        low, high = value_range(row)
        assert low < high, row


def test_ranges_for_the_same_code_and_unit_do_not_overlap():
    overlapping = [
        (first, second)
        for first, second in combinations(table("unit_rules"), 2)
        if first["code"] == second["code"]
        and first["from_unit"].lower() == second["from_unit"].lower()
        and max(value_range(first)[0], value_range(second)[0])
        < min(value_range(first)[1], value_range(second)[1])
    ]
    assert overlapping == []


def test_withheld_tests_have_no_standard_unit():
    """Their results are removed, so a unit for them is a leftover."""
    assert sorted(set(codes("withheld_tests")) & set(codes("canonical_units"))) == []
