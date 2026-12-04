from collections.abc import Callable

import pytest
from strategies import frame_snapshot

from miniframe import DataFrame


def assert_frame_consistent(frame: DataFrame) -> None:
    schema = frame.schema
    assert frame.shape == (frame.height, len(schema))
    assert list(schema) == frame.columns
    if schema:
        assert len(frame.rows()) == frame.height
    for name, dtype in schema.items():
        series = frame[name]
        assert series.name == name
        assert series.dtype is dtype
        assert len(series) == frame.height
        series._column.check_invariants()


def assert_fails(
    operation: Callable[[], object],
    error: type[Exception],
    message: str,
    *frames: DataFrame,
) -> None:
    """Check an exact exception and preserve every supplied input frame."""
    before = [frame_snapshot(frame) for frame in frames]
    try:
        with pytest.raises(error) as caught:
            operation()
        assert type(caught.value) is error, (
            f"expected {error.__name__}, got {type(caught.value).__name__}"
        )
        actual = str(caught.value)
        assert actual == message, f"expected {message!r}, got {actual!r}"
    finally:
        assert [frame_snapshot(frame) for frame in frames] == before


def assert_frame_storage_matches(restored: DataFrame, original: DataFrame) -> None:
    """Check exact MF1 storage, including ownership and preserved categorical codes."""
    assert_frame_consistent(restored)
    assert_frame_consistent(original)
    assert frame_snapshot(restored) == frame_snapshot(original)
    for name in original.columns:
        assert restored[name]._column is not original[name]._column


def corrupt_int64_null_placeholder(frame: DataFrame, name: str, position: int) -> None:
    column = frame[name]._column
    assert column.get(position) is None
    column.int64_storage()[position] = 2


def integer(value: object) -> int:
    """Return a cell or position that the test requires to be a plain int."""
    assert type(value) is int, value
    return value


def number(value: object) -> float:
    """Return a cell that the test requires to be a non-null, non-Boolean number."""
    assert isinstance(value, int | float) and not isinstance(value, bool), value
    return value
