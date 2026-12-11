import os
import sys

import pytest
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.database import DirectoryBasedExampleDatabase
from mutation_support import recursion_limit

from miniframe import column

sys.setrecursionlimit(recursion_limit(os.environ, sys.getrecursionlimit()))
column.DEBUG_INVARIANTS = True

# Hypothesis gives CI runs database=None by default; keep the cached example database there too.
settings.register_profile(
    "dev",
    max_examples=100,
    derandomize=False,
    print_blob=True,
    database=DirectoryBasedExampleDatabase(".hypothesis/examples"),
)
settings.register_profile(
    "ci",
    max_examples=500,
    derandomize=False,
    print_blob=True,
    database=DirectoryBasedExampleDatabase(".hypothesis/examples"),
)
settings.register_profile(
    "mutation", max_examples=30, derandomize=True, deadline=None, print_blob=True
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))


@pytest.fixture(scope="session")
def arrow_ready() -> None:
    """Initialize the Arrow array adapter before Hypothesis times its oracle calls."""
    import pyarrow as pa

    pa.array([], type=pa.int64())


@pytest.fixture(scope="session", autouse=True)
def unicode_ready() -> None:
    """Build Hypothesis's cached Unicode tables before a health check times a text draw."""
    st.text().validate()
