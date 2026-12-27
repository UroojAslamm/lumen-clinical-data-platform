"""An independent second opinion on the cohort question, using only the standard library.

Question: how many patients aged 18 or over when they started metformin, with type 2
diabetes, had at least one HbA1c above 5.7% on a later day than their first metformin date?

This file shares no code with the platform, so agreement between the two is evidence that
neither one misread the question. Each CSV file is streamed row by row.
"""

import argparse
import csv
import re
from collections import Counter
from collections.abc import Iterator
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

TYPE_2_DIABETES = "44054006"  # SNOMED
HBA1C = "4548-4"  # LOINC
DRUG = "metformin"
ADULT_AGE = 18
THRESHOLD_PERCENT = Decimal("5.7")
# Master equation from mmol/mol to percent.
MMOL_SLOPE = Decimal("0.09148")
MMOL_INTERCEPT = Decimal("2.152")

DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_day(text: str) -> date | None:
    """Return the calendar date as written (first 10 characters), or None if not a real one."""
    day = text.strip()[:10]
    if not DATE_SHAPE.fullmatch(day):
        return None
    try:
        return date.fromisoformat(day)
    except ValueError:
        return None


def completed_years(birth: date, day: date) -> int:
    """Return the age in completed years; a 29 February birthday falls on 1 March otherwise."""
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))


def parse_percent(value: str, units: str) -> tuple[Decimal | None, str]:
    """Return (HbA1c in percent, "") or (None, reason for skipping)."""
    if not value.strip():
        return None, "blank value"
    try:
        number = Decimal(value.strip())
    except InvalidOperation:
        return None, "value not a number"
    if not number.is_finite():
        return None, "value not a number"
    unit = units.strip().lower()
    if unit == "%":
        return number, ""
    if unit == "mmol/mol":
        return MMOL_SLOPE * number + MMOL_INTERCEPT, ""
    return None, "other unit"


def _rows(
    path: Path, wanted: tuple[str, ...], records: dict[str, int], skips: Counter[str]
) -> Iterator[tuple[str, ...]]:
    """Stream the wanted columns of a file and count every data record, malformed ones too."""
    count = 0
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        reader = csv.reader(handle)
        header = [name.strip() for name in next(reader)]
        width = len(header)
        places = [header.index(name) for name in wanted]
        for row in reader:
            if not row:  # an empty line is not a record
                continue
            count += 1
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


def _run(folder: Path, today: date | None = None) -> tuple[dict, Counter[str]]:
    """Return the public result, and how many rows each rule removed (first rule failed)."""
    today = today or date.today()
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
    columns = ("PATIENT", "CODE")
    for patient, code in _rows(folder / "conditions.csv", columns, records, skips):
        # A diagnosis counts from any date, so START is not examined at all.
        if code.strip() == TYPE_2_DIABETES and patient.strip() in births:
            diabetic.add(patient.strip())

    first_metformin: dict[str, date] = {}
    columns = ("START", "PATIENT", "DESCRIPTION")
    for start, patient, drug in _rows(folder / "medications.csv", columns, records, skips):
        if DRUG not in drug.lower():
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
        if patient in diabetic and completed_years(births[patient], started) >= ADULT_AGE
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
        if started is not None and day > started and percent > THRESHOLD_PERCENT:
            matching.add(patient)

    return {"answer": len(matching), "patients": matching, "records": records}, skips


def second_opinion(folder: Path) -> dict:
    """Return the answer, the matching raw patient IDs (internal use only) and record counts."""
    result, _ = _run(folder)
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
