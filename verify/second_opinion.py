"""An independent second opinion on the cohort question, using only the standard library.

Question: how many patients aged 18 or over when they started metformin, with type 2
diabetes, had at least one HbA1c above 5.7% on a later day than their first metformin date?

This file shares no code with the platform, so agreement between the two is evidence that
neither one misread the question. Each CSV file is streamed row by row.
"""

import argparse
import csv
import operator
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HBA1C = "4548-4"  # LOINC
# "Any metformin row" includes rows that give only a brand name.
METFORMIN_NAMES = re.compile(
    "metformin|glucophage|fortamet|glumetza|riomet|janumet|jentadueto|invokamet|synjardy|xigduo"
    "|kombiglyze|kazano|actoplus|avandamet|prandimet|glucovance|metaglip|segluromet|trijardy"
    "|qternmet",
    re.IGNORECASE,
)
COMPARE = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}
# Master equation from mmol/mol to percent.
MMOL_SLOPE = Decimal("0.09148")
MMOL_INTERCEPT = Decimal("2.152")

DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}([T ][0-9:.Z+-]+)?")
NUMBER_SHAPE = re.compile(r"[+-]?[0-9]*[.]?[0-9]+([eE][+-]?[0-9]+)?")
# Values are compared to six decimals, so a rounding artefact such as 5.7000000000000002 is 5.7.
SIX_DECIMALS = Decimal("0.000001")
# No living person has an HbA1c outside this range. Such a value is in another unit.
POSSIBLE_PERCENT = (Decimal("0.1"), Decimal(25))


@dataclass(frozen=True)
class Question:
    """The official question. Small variations can be checked by changing a field."""

    diagnosis: str = "44054006"  # SNOMED, type 2 diabetes
    min_age: int = 18
    op: str = ">"
    percent: Decimal = Decimal("5.7")
    same_day_counts: bool = False


def parse_day(text: str) -> date | None:
    """Return the calendar date as written (first 10 characters), or None if not a real one."""
    text = text.strip()
    if not DATE_SHAPE.fullmatch(text):
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def completed_years(birth: date, day: date) -> int:
    """Return the age in completed years; a 29 February birthday falls on 1 March otherwise."""
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))


def parse_percent(value: str, units: str) -> tuple[Decimal | None, str]:
    """Return (HbA1c in percent, "") or (None, reason for skipping)."""
    if not value.strip():
        return None, "blank value"
    if not NUMBER_SHAPE.fullmatch(value.strip()):
        return None, "value not a number"
    number = Decimal(value.strip())
    unit = units.strip().lower()
    if unit == "mmol/mol":
        number = MMOL_SLOPE * number + MMOL_INTERCEPT
    elif unit != "%":
        return None, "other unit"
    lowest, highest = POSSIBLE_PERCENT
    if not lowest <= number <= highest:
        return None, "impossible value"
    return number.quantize(SIX_DECIMALS, ROUND_HALF_UP), ""


def _rows(
    path: Path, wanted: tuple[str, ...], records: dict[str, int], skips: Counter[str]
) -> Iterator[tuple[str, ...]]:
    """Stream the wanted columns of a file and count every data record, malformed ones too."""
    count = 0

    def complete_lines(lines: Iterable[str]) -> Iterator[str]:
        """One line is one record. A line with an unclosed quote is counted, then skipped."""
        nonlocal count
        for line in lines:
            if not line.strip():
                continue
            count += 1
            if line.count('"') % 2:
                skips[f"{path.name}: unclosed quote"] += 1
            else:
                yield line.replace("\0", "")

    with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        header = [name.strip() for name in next(csv.reader(handle))]
        reader = csv.reader(complete_lines(handle))
        width = len(header)
        places = [header.index(name) for name in wanted]
        for row in reader:
            if len(row) != width:
                skips[f"{path.name}: wrong number of columns"] += 1
                continue
            yield tuple([row[place] for place in places])
    records[path.name] = count


def _check_day(text: str, birth: date | None, today: date) -> tuple[date | None, str]:
    """Return (event date, "") or (None, reason for skipping)."""
    day = parse_day(text)
    if day is None:
        return None, "not a real date"
    if day > today:
        return None, "date after today"
    if birth is None:
        return None, "birth date unknown"
    if day < birth:
        return None, "date before birth"
    return day, ""


def _run(folder: Path, question: Question) -> tuple[dict, Counter[str]]:
    """Return the public result, and how many rows each rule removed (first rule failed)."""
    today = date.today()
    folder = Path(folder)
    records: dict[str, int] = {}
    skips: Counter[str] = Counter()

    births: dict[str, date | None] = {}
    columns = ("Id", "BIRTHDATE")
    for patient, born in _rows(folder / "patients.csv", columns, records, skips):
        patient = patient.strip()
        birth = parse_day(born)
        if birth is not None and birth > today:
            birth = None
        # A repeated patient row never replaces a birth date that is already known.
        if patient and births.get(patient) is None:
            births[patient] = birth

    diabetic: set[str] = set()
    columns = ("START", "PATIENT", "CODE")
    for start, patient, code in _rows(folder / "conditions.csv", columns, records, skips):
        patient = patient.strip()
        if code.strip() != question.diagnosis or patient not in births:
            continue
        # A diagnosis counts from any date, before or after metformin, but the date must be real.
        day, reason = _check_day(start, births[patient], today)
        if day is None:
            skips[f"diabetes: {reason}"] += 1
        else:
            diabetic.add(patient)

    first_metformin: dict[str, date] = {}
    columns = ("START", "PATIENT", "CODE", "DESCRIPTION")
    for start, patient, code, drug in _rows(folder / "medications.csv", columns, records, skips):
        if not METFORMIN_NAMES.search(drug):
            continue
        if not code.strip():
            skips["metformin: blank code"] += 1
            continue
        patient = patient.strip()
        if patient not in births:
            skips["metformin: patient not in patients.csv"] += 1
            continue
        day, reason = _check_day(start, births[patient], today)
        if day is None:
            skips[f"metformin: {reason}"] += 1
            continue
        if patient not in first_metformin or day < first_metformin[patient]:
            first_metformin[patient] = day

    candidates = {
        patient: started
        for patient, started in first_metformin.items()
        if patient in diabetic and completed_years(births[patient], started) >= question.min_age
    }

    matching: set[str] = set()
    columns = ("DATE", "PATIENT", "CODE", "VALUE", "UNITS")
    for taken, patient, code, value, units in _rows(
        folder / "observations.csv", columns, records, skips
    ):
        if code.strip() != HBA1C:
            continue
        patient = patient.strip()
        if patient not in births:
            skips["HbA1c: patient not in patients.csv"] += 1
            continue
        day, reason = _check_day(taken, births[patient], today)
        if day is None:
            skips[f"HbA1c: {reason}"] += 1
            continue
        percent, reason = parse_percent(value, units)
        if percent is None:
            skips[f"HbA1c: {reason}"] += 1
            continue
        started = candidates.get(patient)
        if started is None or not COMPARE[question.op](percent, question.percent):
            continue
        if day > started or (question.same_day_counts and day == started):
            matching.add(patient)

    return {"answer": len(matching), "patients": matching, "records": records}, skips


def second_opinion(folder: Path, question: Question = Question()) -> dict:  # noqa: B008
    """Return the answer, the matching raw patient IDs (internal use only) and record counts."""
    result, _ = _run(folder, question)
    return result


def main() -> None:
    """Print the record counts and the answer, and nothing about any patient."""
    parser = argparse.ArgumentParser(description="Independent check of the cohort question.")
    parser.add_argument("--data", type=Path, required=True, help="folder with the four CSV files")
    result = second_opinion(parser.parse_args().data)
    for name, count in result["records"].items():
        print(f"{name}: {count} records")
    print(f"answer: {result['answer']}")


if __name__ == "__main__":
    main()
