"""The disclosure guard: every rule, at its exact boundary."""

import re
import threading

import duckdb
import pytest

from api.guard import MESSAGES, Answered, Guard, Refused

POPULATION = {f"P-{n:03}" for n in range(100)}


def people(start: int, stop: int) -> set[str]:
    return {f"P-{n:03}" for n in range(start, stop)}


@pytest.fixture
def guard(tmp_path):
    return Guard(tmp_path / "guard.duckdb", "data-a", POPULATION)


def outcome(result: Answered | Refused) -> int | str:
    return result.count if isinstance(result, Answered) else result.rule


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (0, "small_count"),
        (1, "small_count"),
        (9, "small_count"),
        (10, 10),
        (90, 90),  # 10 people remain
        (91, "small_remainder"),  # 9 people remain
        (99, "small_remainder"),
        (100, 100),  # nobody remains
    ],
)
def test_count_and_remainder_boundaries(guard, size, expected):
    assert outcome(guard.release("size", people(0, size))) == expected


@pytest.mark.parametrize(
    ("second", "expected"),
    [
        (people(0, 41), "differencing"),  # adds 1
        (people(0, 49), "differencing"),  # adds 9
        (people(0, 50), 50),  # adds 10
        (people(0, 39), "differencing"),  # drops 1
        (people(0, 31), "differencing"),  # drops 9
        (people(0, 30), 30),  # drops 10
        (people(1, 41), "differencing"),  # same size, swaps 1 person
        (people(1, 60), "differencing"),  # drops 1 and adds 20
        (people(10, 50), 40),  # swaps 10
        (people(40, 80), 40),  # nobody in common
        (people(0, 40), 40),  # identical
    ],
)
def test_difference_with_an_earlier_answer(guard, second, expected):
    assert outcome(guard.release("first", people(0, 40))) == 40
    assert outcome(guard.release("second", second)) == expected


def test_every_earlier_answer_is_compared_not_only_the_last(guard):
    guard.release("old", people(0, 20))
    guard.release("new", people(50, 80))
    assert outcome(guard.release("close to the old one", people(0, 21))) == "differencing"


def test_a_repeat_is_allowed_and_stored_once(guard):
    for _ in range(3):
        assert outcome(guard.release("same", people(0, 20))) == 20
    with duckdb.connect(str(guard.path)) as con:
        assert con.execute("SELECT COUNT(*) FROM answered").fetchall() == [(1,)]


def test_refused_cohorts_are_not_stored(guard):
    guard.release("first", people(0, 40))
    guard.release("refused", people(0, 45))
    # 50 is close to the refused 45, but not to the answered 40.
    assert outcome(guard.release("third", people(0, 50))) == 50


def test_history_survives_a_restart(guard):
    guard.release("first", people(0, 40))
    reopened = Guard(guard.path, "data-a", POPULATION)
    assert outcome(reopened.release("second", people(0, 41))) == "differencing"


def test_datasets_have_separate_histories_and_resets(guard):
    other = Guard(guard.path, "data-b", POPULATION)
    guard.release("first", people(0, 40))
    assert outcome(other.release("other data", people(0, 41))) == 41

    guard.reset()
    assert outcome(guard.release("after reset", people(0, 42))) == 42
    assert outcome(other.release("not reset", people(0, 42))) == "differencing"


def test_simultaneous_requests_cannot_slip_past(tmp_path):
    """Eight cohorts that differ by one person arrive together, each with its own Guard."""
    path = tmp_path / "guard.duckdb"
    barrier = threading.Barrier(8)
    results = []

    def ask(extra: int) -> None:
        guard = Guard(path, "data-a", POPULATION)
        pids = people(0, 40) | {f"P-{50 + extra:03}"}
        barrier.wait()
        results.append(outcome(guard.release("race", pids)))

    threads = [threading.Thread(target=ask, args=(n,)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results, key=str) == [41] + ["differencing"] * 7


def test_a_damaged_history_refuses(guard):
    guard.path.write_bytes(b"this is not a database" * 500)
    assert outcome(guard.release("damaged", people(0, 40))) == "guard_unavailable"


def test_a_history_that_cannot_be_created_refuses(tmp_path):
    (tmp_path / "file").write_text("a file where a folder should be")
    guard = Guard(tmp_path / "file" / "guard.duckdb", "data-a", POPULATION)
    assert outcome(guard.release("no folder", people(0, 40))) == "guard_unavailable"


def test_a_failed_write_refuses(guard):
    with duckdb.connect(str(guard.path)) as con:
        con.execute(
            """CREATE TABLE answered (
                dataset_id VARCHAR, pids VARCHAR[], CHECK (dataset_id <> 'data-a'))"""
        )
    assert outcome(guard.release("cannot be stored", people(0, 40))) == "guard_unavailable"


def test_people_outside_the_population_are_an_error(guard):
    with pytest.raises(ValueError, match="outside the population"):
        guard.release("wrong data", people(0, 40) | {"stranger"})


def test_a_refusal_holds_no_number():
    for rule, message in MESSAGES.items():
        refusal = Refused("label", rule)
        assert vars(refusal) == {"label": "label", "rule": rule}
        assert refusal.message == message
        assert not re.search(r"\d", message)
