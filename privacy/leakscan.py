"""Searches every output for original identifiers. An empty result means that none was found.

How a file is searched depends on its content, not on its name:

- Text (CSV, JSON, HTML, JS, logs): word by word, in one pass, with set lookups.
- DuckDB: every distinct value of every text column, then the raw bytes of the file.
- Anything else, such as images: the raw bytes.

Single names are matched as whole words, except in folders called "vendor" and in hand-written files
scanned with single_names=False. Third-party code names its authors, and ordinary prose contains
surnames, so only the other identifiers are searched for there.

The raw byte search finds text that no query returns any more, such as a deleted row. In a DuckDB
file, neighbouring values can touch each other, so this search ignores word boundaries, compares
the exact spelling, and leaves out single names without digits. It is only a second net: DuckDB
compresses most text, and a compressed value is usually not readable in the bytes. The real
protection against deleted values is that the release is always built as a new file.

Real dates, cities, ZIP codes and rounded coordinates are not detected. See also the limits
described in `privacy.identifiers`.
"""

import hashlib
import hmac
import html
import mmap
import re
import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import chain, islice
from pathlib import Path
from urllib.parse import unquote

import duckdb

from privacy.identifiers import PATIENT_NAME, PREFIX_LENGTH, WORD, Identifiers, fold

UUID_PATTERN = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
UUID_TEXT = re.compile(UUID_PATTERN)  # searched in folded text, which is lower-case
UUID_BYTES = re.compile(UUID_PATTERN.encode(), re.IGNORECASE)
READABLE_BYTES = re.compile(rb"[\x20-\x7e\x80-\xff]{%d,}" % PREFIX_LENGTH)
ESCAPE = re.compile(r"\\(?:u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|([bfnrt])|(.))")

NOT_TEXT = re.compile(
    r"U?(TINY|SMALL|BIG|HUGE)?INT|DECIMAL|DOUBLE|FLOAT|DATE|TIME|BOOLEAN|INTERVAL"
)
TEXT_COLUMNS = """
SELECT schema_name, table_name, column_name, data_type FROM duckdb_columns()
WHERE NOT internal AND database_name = current_database()
"""

CHUNK_CHARACTERS = 1_000_000
MAX_HITS_PER_FILE = 100  # enough to act on, and a complete leak does not fill the memory

# A new salt in every process. A plain hash of an SSN could be reversed by trying all numbers.
_SALT = secrets.token_bytes(16)


class LeakScanError(Exception):
    """The scan could not look at everything, so it must not report a clean result."""


@dataclass(frozen=True)
class Hit:
    """Where a leak is, without the leaked value.

    Equal fingerprints mean the same value, but only within one run.
    """

    file: str
    location: str
    kind: str
    fingerprint: str


def scan(identifiers: Identifiers, paths: list[Path], *, single_names: bool = True) -> list[Hit]:
    """Search files and folders. Raises if a path is missing or a folder holds no files.

    Use single_names=False only for hand-written files (web/, docs/): they never receive data rows,
    and ordinary words match surnames. Such a folder may also be empty.
    """
    hits: list[Hit] = []
    for root in map(Path, paths):
        for file in _files(root, may_be_empty=not single_names):
            inside_vendor = "vendor" in file.relative_to(root.parent).parts
            found = _scan_file(identifiers, file, names=single_names and not inside_vendor)
            hits.extend(islice(_unique(found), MAX_HITS_PER_FILE))
    return hits


def scan_text(identifiers: Identifiers, text: str, source: str = "text") -> list[Hit]:
    """Search one string, for example an API response."""
    return list(_unique(_scan_text(identifiers, text, source)))


def _files(root: Path, may_be_empty: bool) -> list[Path]:
    if not root.exists():
        raise LeakScanError(f"Nothing to scan: {root} does not exist.")
    files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    if not files and not may_be_empty:
        raise LeakScanError(f"Nothing to scan: {root} is empty.")
    return files


def _scan_file(identifiers: Identifiers, path: Path, names: bool) -> Iterator[Hit]:
    with path.open("rb") as file:
        head = file.read(8192)
    if head[8:12] == b"DUCK":
        return chain(_scan_database(identifiers, path), _scan_bytes(identifiers, path))
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):  # PowerShell writes logs like this
        return _scan_text_file(identifiers, path, "utf-16", names)
    if b"\0" in head:
        return _scan_bytes(identifiers, path)
    return _scan_text_file(identifiers, path, "utf-8-sig", names)


def _scan_text_file(
    identifiers: Identifiers, path: Path, encoding: str, names: bool
) -> Iterator[Hit]:
    first_line = 1
    with path.open(encoding=encoding, errors="replace") as file:
        # Each chunk ends at the end of a line, so no word is cut in two.
        while chunk := file.read(CHUNK_CHARACTERS) + file.readline():
            yield from _scan_text(identifiers, chunk, str(path), names, first_line)
            first_line += chunk.count("\n")


def _scan_text(
    identifiers: Identifiers, text: str, source: str, names: bool = True, first_line: int = 1
) -> Iterator[Hit]:
    # Both forms are searched: "\n" is a line break in JSON, but part of a path in a log file.
    for version in dict.fromkeys((text, _decode(text))):
        folded = fold(version)
        for position, kind, value in _matches(identifiers, folded):
            if names or kind != PATIENT_NAME:
                line = first_line + folded.count("\n", 0, position)
                yield Hit(source, f"line {line}", kind, _fingerprint(value))


def _matches(identifiers: Identifiers, folded: str) -> Iterator[tuple[int, str, str]]:
    """Yield position, kind and value of every identifier in folded text."""
    found = list(WORD.finditer(folded))
    words = [match.group() for match in found]
    for index, word in enumerate(words):
        for length in identifiers.lengths.get(word, ()):
            value = " ".join(words[index : index + length])
            if kind := identifiers.kinds.get(value):
                yield found[index].start(), kind, value
    for match in UUID_TEXT.finditer(folded):
        yield match.start(), "UUID", match.group()


def _scan_database(identifiers: Identifiers, path: Path) -> Iterator[Hit]:
    with duckdb.connect(str(path), read_only=True) as con:
        for schema, table, column, data_type in con.execute(TEXT_COLUMNS).fetchall():
            if NOT_TEXT.match(data_type):
                continue
            source = ".".join('"' + name.replace('"', '""') + '"' for name in (schema, table))
            quoted_column = '"' + column.replace('"', '""') + '"'
            con.execute(
                f"SELECT DISTINCT {quoted_column}::VARCHAR FROM {source}"  # noqa: S608 - quoted
            )
            while rows := con.fetchmany(10_000):
                for (value,) in rows:
                    for hit in _scan_text(identifiers, value or "", str(path)):
                        yield Hit(hit.file, f"{table}.{column}", hit.kind, hit.fingerprint)


def _scan_bytes(identifiers: Identifiers, path: Path) -> Iterator[Hit]:
    if path.stat().st_size == 0:
        return
    with path.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for match in UUID_BYTES.finditer(data):
            yield _byte_hit(path, match.start(), "UUID", match.group())
        for run in READABLE_BYTES.finditer(data):
            text = run.group()
            for start in range(len(text) - PREFIX_LENGTH + 1):
                candidates = identifiers.literals.get(text[start : start + PREFIX_LENGTH], {})
                for value, kind in candidates.items():
                    if text.startswith(value, start):
                        yield _byte_hit(path, run.start() + start, kind, value)


def _byte_hit(path: Path, position: int, kind: str, value: bytes) -> Hit:
    return Hit(str(path), f"byte {position}", kind, _fingerprint(fold(value.decode("utf-8"))))


def _decode(text: str) -> str:
    """Resolve URL, JSON, JavaScript and HTML escapes, so that "Jos\\u00e9" becomes "José"."""
    return html.unescape(ESCAPE.sub(_unescape, unquote(text)))


def _unescape(match: re.Match[str]) -> str:
    code = match[1] or match[2]
    if code:
        return chr(int(code, 16))
    return " " if match[3] else match[4]


def _fingerprint(value: str) -> str:
    normalized = " ".join(WORD.findall(value))
    return hmac.new(_SALT, normalized.encode("utf-8", "replace"), hashlib.sha256).hexdigest()[:8]


def _unique(hits: Iterator[Hit]) -> Iterator[Hit]:
    """Drop repeated reports of one value at one place. The first one has the most precise kind."""
    seen = set()
    for hit in hits:
        place = (hit.file, hit.location, hit.fingerprint)
        if place not in seen:
            seen.add(place)
            yield hit
