"""The original values that must never appear in an output, prepared for a fast search.

Every value is split into lower-case words, and a match is a run of the same words. So
"999-12-3456", "12 Main St." and "O'Example601" need no special treatment, and other punctuation
between the words does not hide a leak.

Not every value can be searched for:

- A bare number under 7 digits is skipped. It would match counts, codes and lab values everywhere.
  ZIP codes are not searched for at all, for the same reason.
- A value without any digit, such as "unknown" in a licence column, is not an identifier.
- Names in this dataset usually end in digits ("Smith123"). That form is always searched for, and
  so is every full name, with and without digits. A single name without digits is skipped if it has
  under 3 letters, or if it also occurs in the clinical texts or in the list of common words.
  `skipped_names` tells how many were skipped.
"""

import re
import unicodedata
from dataclasses import dataclass, field

import duckdb

from privacy.common_words import COMMON_WORDS

PATIENT_NAME = "patient name"
FULL_NAME = "full name"

WORD = re.compile(r"[^\W_]+")
ACCENT = re.compile(r"[\u0300-\u036f]+")
DIGITS = re.compile(r"\d+")

SHORTEST_VALUE = 5
SHORTEST_NUMBER = 7
SHORTEST_NAME = 3
PREFIX_LENGTH = 6  # the raw byte search looks up the first 6 bytes of a value

PATIENT_VALUES = """
SELECT Id, SSN, DRIVERS, PASSPORT, ADDRESS, LAT, LON, "FIRST", "LAST", MAIDEN FROM raw_patients
"""

# Every UUID counts as a leak, known or not, so only IDs of another shape must be remembered.
# This keeps some hundred thousand encounter IDs out of memory.
OTHER_IDS = """
SELECT DISTINCT id FROM (
    SELECT ENCOUNTER AS id FROM raw_conditions
    UNION ALL SELECT ENCOUNTER FROM raw_medications
    UNION ALL SELECT ENCOUNTER FROM raw_observations
    UNION ALL SELECT PAYER FROM raw_medications
    UNION ALL SELECT PATIENT FROM raw_conditions
    UNION ALL SELECT PATIENT FROM raw_medications
    UNION ALL SELECT PATIENT FROM raw_observations
)
WHERE NOT regexp_full_match(lower(id), '[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}')
"""

# The words of these columns are clinical or general, so they are normal in a release.
RELEASED_TEXTS = """
SELECT DESCRIPTION FROM raw_conditions
UNION SELECT DESCRIPTION FROM raw_medications
UNION SELECT REASONDESCRIPTION FROM raw_medications
UNION SELECT DESCRIPTION FROM raw_observations
UNION SELECT UNITS FROM raw_observations
UNION SELECT "VALUE" FROM raw_observations WHERE TRY_CAST("VALUE" AS DOUBLE) IS NULL
UNION SELECT RACE FROM raw_patients
UNION SELECT ETHNICITY FROM raw_patients
UNION SELECT GENDER FROM raw_patients
UNION SELECT MARITAL FROM raw_patients
"""


def fold(text: str) -> str:
    """Lower-case the text and remove accents, so "José" and "JOSE" are equal."""
    if not text.isascii():
        text = ACCENT.sub("", unicodedata.normalize("NFKD", text))
    return text.casefold()


def split_words(text: str) -> list[str]:
    return WORD.findall(fold(text))


@dataclass
class Identifiers:
    """Search tables. No field appears in repr(), so a traceback or log cannot print a value."""

    # "999 12 3456" -> "SSN". The key holds the words of a value, joined by spaces.
    kinds: dict[str, str] = field(default_factory=dict, repr=False)
    # First word of a value -> the possible numbers of words, so that most words cost one lookup.
    lengths: dict[str, set[int]] = field(default_factory=dict, repr=False)
    # First bytes of a value -> the complete values as written, for the raw byte search.
    literals: dict[bytes, dict[bytes, str]] = field(default_factory=dict, repr=False)
    skipped: set[str] = field(default_factory=set, repr=False)

    @property
    def skipped_names(self) -> int:
        """How many names without digits are not searched for."""
        return len(self.skipped)

    @classmethod
    def from_raw(cls, con: duckdb.DuckDBPyConnection, own_text: str = "") -> "Identifiers":
        """Collect the originals from the raw text tables of the staging connection.

        own_text holds the fixed sentences that the program itself prints. Their words are ordinary:
        without this, a patient named Blank would clash with the reason "The result is blank".
        """
        found = cls()
        texts = con.execute(RELEASED_TEXTS).fetchall()
        ordinary = COMMON_WORDS.union(split_words(own_text))
        ordinary = ordinary.union(*(split_words(text) for (text,) in texts if text))
        for row in con.execute(PATIENT_VALUES).fetchall():
            patient_id, ssn, licence, passport, address, lat, lon, first, last, maiden = row
            found.add_value("patient ID", patient_id)
            found.add_value("SSN", ssn)
            found.add_value("driver licence", licence)
            found.add_value("passport", passport)
            found.add_value("street address", address)
            found.add_value("coordinate", lat)
            found.add_value("coordinate", lon)
            for name in (first, last, maiden):
                found.add_name(PATIENT_NAME, name, ordinary)
            for surname in (last, maiden):
                if first and surname:
                    found.add_name(FULL_NAME, f"{first} {surname}", ordinary)
                    found.add_name(FULL_NAME, f"{surname} {first}", ordinary)
        for (other_id,) in con.execute(OTHER_IDS).fetchall():
            found.add_value("record ID", other_id)
        return found

    def add_value(self, kind: str, value: str | None) -> None:
        """Add a value that contains digits, both as written and without its punctuation."""
        words = split_words(value or "")
        compact = "".join(words)
        shortest = SHORTEST_NUMBER if compact.isdigit() else SHORTEST_VALUE
        if len(compact) < shortest or not DIGITS.search(compact):
            return
        self._add(kind, words, value)
        if kind in ("patient ID", "SSN"):
            self._add(kind, [compact], compact)

    def add_name(self, kind: str, name: str | None, ordinary: frozenset[str]) -> None:
        """Add a name with its digits and without them. Skip an ordinary single name."""
        name = name or ""
        if DIGITS.search(name) and split_words(DIGITS.sub("", name)):
            self._add(kind, split_words(name), name)
        plain = DIGITS.sub("", name)
        words = split_words(plain)
        if not words:
            return
        is_full_name = kind == FULL_NAME and len(words) > 1
        is_ordinary = len("".join(words)) < SHORTEST_NAME or ordinary.issuperset(words)
        if is_ordinary and not is_full_name:
            self.skipped.add(" ".join(words))
        else:
            # A name without digits is too short and too common for the raw byte search.
            self._add(kind, words, plain if is_full_name else None)

    def _add(self, kind: str, words: list[str], literal: str | None) -> None:
        self.kinds.setdefault(" ".join(words), kind)
        self.lengths.setdefault(words[0], set()).add(len(words))
        data = (literal or "").strip().encode("utf-8")
        if len(data) >= PREFIX_LENGTH:
            self.literals.setdefault(data[:PREFIX_LENGTH], {}).setdefault(data, kind)
