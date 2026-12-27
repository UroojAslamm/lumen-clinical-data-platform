"""The disclosure guard. Every number that leaves the system passes through Guard.release."""

import threading
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import duckdb

MIN_GROUP = 10

# Fixed sentences. They must never contain a number taken from the data.
MESSAGES = {
    "small_count": "Refused: fewer than ten patients match, so a count could point to a person.",
    "small_remainder": "Refused: almost everyone matches, so the few who do not would stand out.",
    "differencing": "Refused: together with an earlier answer, this would isolate a few people.",
    "guard_unavailable": "Refused: the privacy history is unavailable, so nothing can be released.",
}

# One lock for the whole process, because several Guard objects can share one history file.
# DuckDB's own file lock keeps other processes out.
_lock = threading.Lock()


@dataclass(frozen=True)
class Answered:
    label: str
    count: int


@dataclass(frozen=True)
class Refused:
    """Holds the rule only. There is no count here to leak by accident."""

    label: str
    rule: str

    @property
    def message(self) -> str:
        return MESSAGES[self.rule]


class Guard:
    """Decides whether the size of a patient set may be released for one dataset."""

    def __init__(self, path: Path, dataset_id: str, population: set[str]):
        self.path = Path(path)
        self.dataset_id = dataset_id
        self.population = frozenset(population)

    def release(self, label: str, pids: set[str]) -> Answered | Refused:
        pids = frozenset(pids)
        if not pids <= self.population:
            raise ValueError("The cohort contains someone outside the population.")
        if len(pids) < MIN_GROUP:
            return Refused(label, "small_count")
        if _is_small_group(self.population - pids):
            return Refused(label, "small_remainder")
        try:
            # Checking and storing under one lock stops two requests from passing side by side.
            with _lock, closing(self._open_history()) as history:
                allowed = self._check_and_store(history, pids)
        except (duckdb.Error, OSError):
            return Refused(label, "guard_unavailable")
        return Answered(label, len(pids)) if allowed else Refused(label, "differencing")

    def reset(self) -> None:
        """Forget the answered cohorts of this dataset. For the operator, never for the API."""
        with _lock, closing(self._open_history()) as history:
            history.execute("DELETE FROM answered WHERE dataset_id = ?", [self.dataset_id])

    def _open_history(self) -> duckdb.DuckDBPyConnection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        history = duckdb.connect(str(self.path))
        history.execute(
            """CREATE TABLE IF NOT EXISTS answered (
                dataset_id VARCHAR NOT NULL, pids VARCHAR[] NOT NULL)"""
        )
        return history

    def _check_and_store(self, history: duckdb.DuckDBPyConnection, pids: frozenset[str]) -> bool:
        """Return False if an earlier answer is too close. Otherwise remember this cohort."""
        rows = history.execute("SELECT pids FROM answered WHERE dataset_id = ?", [self.dataset_id])
        seen_before = False
        while row := rows.fetchone():
            earlier = frozenset(row[0])
            if _is_small_group(pids - earlier) or _is_small_group(earlier - pids):
                return False
            seen_before = seen_before or earlier == pids
        if not seen_before:
            history.execute("INSERT INTO answered VALUES (?, ?)", [self.dataset_id, sorted(pids)])
        return True


def _is_small_group(people: frozenset[str]) -> bool:
    return 0 < len(people) < MIN_GROUP
