"""Pseudonyms and date shifts, both derived from the secret key.

HMAC-SHA256 gives the same patient the same result on every run, without a stored lookup table,
and nobody can compute or check a result without the key. A plain hash would not be enough:
anyone with a list of patient IDs could hash them all and compare.

The two labels keep the results independent, so a pseudonym says nothing about the date shift.
"""

import base64
import hashlib
import hmac

PSEUDONYM_LENGTH = 20  # 20 base32 characters are 100 bits, so a collision is not a practical risk
MAX_SHIFT_DAYS = 730


def pseudonym(key: bytes, patient_id: str) -> str:
    """Return "P-" and 20 characters. The shape differs from a UUID, so the two never mix up."""
    text = base64.b32encode(_digest(key, "patient:", patient_id)).decode("ascii")
    return "P-" + text[:PSEUDONYM_LENGTH]


def shift_days(key: bytes, patient_id: str) -> int:
    """Return how many days to move this patient's dates back, from 1 to 730.

    Never 0, because then the real dates would be released. Always backwards, because a forward
    shift could put an event after the export date. Such a date is visibly shifted, and it reveals
    a lower limit for the offset.
    """
    number = int.from_bytes(_digest(key, "shift:", patient_id), "big")
    return 1 + number % MAX_SHIFT_DAYS


def _digest(key: bytes, label: str, patient_id: str) -> bytes:
    return hmac.new(key, (label + patient_id).encode("utf-8"), hashlib.sha256).digest()
