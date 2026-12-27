"""Make small test folders from the given data. Every row is a copy of a given row.

The sample stays on disk, so it keeps no identity: names, addresses, ID numbers and coordinates are
left blank, and patient and encounter IDs are replaced by new random ones.
"""

import csv
import random
import uuid
from collections import defaultdict
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

FILES = ("patients", "conditions", "medications", "observations")
ID_COLUMNS = {"Id", "PATIENT"}
DATE_COLUMNS = {"BIRTHDATE", "DEATHDATE", "START", "STOP", "DATE"}
TYPE_2_DIABETES = "44054006"
KEPT_PATIENT_COLUMNS = {"Id", "BIRTHDATE", "DEATHDATE", "GENDER"}
LONGEST_VALUE = 1000  # longer values are ECG images and waveforms

csv.field_size_limit(10_000_000)


def sample(source: Path, out: Path, patients: int = 300, seed: int = 1) -> None:
    """Copy all rows of some patients, in the original order, without the ECG values.

    A third of the patients have type 2 diabetes, so that the research question has matches.
    Most of them also take metformin and have HbA1c results.
    """
    chosen = _choose_patients(source, patients, seed)
    new_ids = defaultdict(lambda: str(uuid.uuid4()))
    out.mkdir(parents=True, exist_ok=True)
    for file in FILES:
        header, rows = _read(source / f"{file}.csv")
        patient = header.index("Id" if file == "patients" else "PATIENT")
        value = header.index("VALUE") if file == "observations" else None
        kept = (
            row
            for row in rows
            if row[patient] in chosen and (value is None or len(row[value]) <= LONGEST_VALUE)
        )
        _write(out / f"{file}.csv", header, (_without_identity(header, r, new_ids) for r in kept))


def _without_identity(header: list[str], row: list[str], new_ids: dict[str, str]) -> list[str]:
    is_patient_row = "BIRTHDATE" in header
    result = []
    for column, value in zip(header, row, strict=True):
        if value and column in {"Id", "PATIENT", "ENCOUNTER"}:
            value = new_ids[value]
        elif column == "PAYER" or (is_patient_row and column not in KEPT_PATIENT_COLUMNS):
            value = ""
        result.append(value)
    return result


def rewrite(
    source: Path,
    out: Path,
    *,
    shuffle_seed: int | None = None,
    duplicate: float = 0.0,
    rename_ids: bool = False,
    shift_days: int | None = None,
) -> None:
    """Copy a small folder with changes that must not change any answer.

    duplicate is the share of rows of each file to repeat. shift_days moves every date, birth and
    death included, by the same number of days for everyone.
    """
    rng = random.Random(shuffle_seed or 0)  # noqa: S311 - repeatable test data, not a secret
    out.mkdir(parents=True, exist_ok=True)
    for file in FILES:
        header, rows = _read(source / f"{file}.csv")
        rows = list(rows)
        for row in rows:
            for index, column in enumerate(header):
                if rename_ids and column in ID_COLUMNS:
                    row[index] = renamed(row[index])
                elif shift_days and column in DATE_COLUMNS:
                    row[index] = shifted(row[index], shift_days)
        rows += rng.sample(rows, round(len(rows) * duplicate))
        if shuffle_seed is not None:
            rng.shuffle(rows)
        _write(out / f"{file}.csv", header, rows)


def renamed(patient_id: str) -> str:
    """The ID that rewrite(rename_ids=True) gives to a patient."""
    return str(uuid.uuid5(uuid.NAMESPACE_OID, patient_id))


def shifted(text: str, days: int) -> str:
    """Move the date and keep the time of day. A blank stays blank."""
    if not text:
        return text
    return (date.fromisoformat(text[:10]) + timedelta(days=days)).isoformat() + text[10:]


def _choose_patients(source: Path, count: int, seed: int) -> set[str]:
    header, rows = _read(source / "conditions.csv")
    patient, code = header.index("PATIENT"), header.index("CODE")
    diabetic = {row[patient] for row in rows if row[code] == TYPE_2_DIABETES}

    header, rows = _read(source / "patients.csv")
    everyone = [row[header.index("Id")] for row in rows]
    random.Random(seed).shuffle(everyone)  # noqa: S311 - a repeatable choice, not a secret

    chosen = [pid for pid in everyone if pid in diabetic][: count // 3]
    others = [pid for pid in everyone if pid not in diabetic]
    return {*chosen, *others[: count - len(chosen)]}


def _read(path: Path) -> tuple[list[str], Iterator[list[str]]]:
    """Return the header and a stream of the rows, so a large file never fills the memory."""
    reader = csv.reader(_lines(path))
    return next(reader), reader


def _lines(path: Path) -> Iterator[str]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        yield from source


def _write(path: Path, header: list[str], rows: Iterator[list[str]] | list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.writer(target, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
