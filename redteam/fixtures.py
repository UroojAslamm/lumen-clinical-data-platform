"""Pytest fixtures shared by test_redteam.py and test_invariance.py.

The folders hold real rows, so they are deleted after use. pytest's own tmp_path would keep them.
"""

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from redteam.sample import sample

DATA = Path(os.environ.get("LUMEN_DATA", "data/coherent-clinical-data-csv"))


@pytest.fixture(scope="session")
def sample_folder() -> Iterator[Path]:
    """A sample of 100 patients, built once for all tests."""
    if not DATA.is_dir():
        pytest.skip(f"The given data is not in {DATA}. Set LUMEN_DATA to its folder.")
    with tempfile.TemporaryDirectory(prefix="lumen-") as folder:
        sample(DATA, Path(folder), patients=100)
        yield Path(folder)


@pytest.fixture
def changed_folder() -> Iterator[Path]:
    """An empty folder for a changed copy of the sample."""
    with tempfile.TemporaryDirectory(prefix="lumen-") as folder:
        yield Path(folder)
