"""Height-preserving operations on nullable columns."""

from collections import deque
from collections.abc import Iterator
from typing import Literal, cast

from ..column import Column
from ..dtype import CellValue, Float64, Int64
from ..kernels.aggregate import _distinct_key, _Extreme, _RemovableAccumulator, reduction_spec
from .join import _gather
from .sort import argsort

type CumulativeOp = Literal["sum", "min", "max"]
type RollingOp = CumulativeOp | Literal["mean"]
type RankMethod = Literal["average", "min", "max", "dense", "ordinal"]


def periods(size: int, minimum: int | None) -> int:
    if type(size) is not int or (minimum is not None and type(minimum) is not int):
        raise TypeError("window_size and min_periods must be built-in integers")
    if size < 1:
        raise ValueError("window_size must be positive")
    if minimum is None:
        return size
    if not 0 <= minimum <= size:
        raise ValueError("min_periods must be between zero and window_size")
    return minimum


def validate_rank(method: RankMethod, descending: bool) -> None:
    if method not in ("average", "min", "max", "dense", "ordinal"):
        raise ValueError(f"unsupported ranking method: {method!r}")
    if type(descending) is not bool:
        raise TypeError("descending must be a bool")


def validate_shift(n: int) -> None:
    if type(n) is not int:
        raise TypeError("shift offset must be a built-in integer")


def _rolling_total(
    column: Column, size: int, minimum: int, state: _RemovableAccumulator
) -> Iterator[CellValue]:
    for i in range(len(column)):
        if i >= size:
            state.remove(column.get(i - size))
        state.update(column.get(i))
        yield state.finish() if state.count >= minimum else None


def _rolling_extreme(
    column: Column, size: int, minimum: int, state: _Extreme
) -> Iterator[CellValue]:
    candidates: deque[int] = deque()
    count = 0
    empty = state.finish()
    for i in range(len(column)):
        if i >= size:
            count -= column.validity.get(i - size)
            if candidates and candidates[0] == i - size:
                candidates.popleft()
        value = column.get(i)
        if value is not None:
            count += 1
            while candidates:
                previous = column.get(candidates[-1])
                assert previous is not None
                if not state.dominates(value, previous):
                    break
                candidates.pop()
            candidates.append(i)
        yield column.get(candidates[0]) if candidates and count >= minimum else empty


def rolling(column: Column, op: RollingOp, size: int, minimum: int | None) -> Column:
    threshold = periods(size, minimum)
    spec = reduction_spec(op, column.dtype)
    state = spec.accumulator(column.dtype)
    if isinstance(state, _Extreme):
        values = _rolling_extreme(column, size, threshold, state)
    else:
        values = _rolling_total(column, size, threshold, cast(_RemovableAccumulator, state))
    return Column(values, spec.output_dtype(column.dtype))


def cumulative(column: Column, op: CumulativeOp) -> Column:
    spec = reduction_spec(op, column.dtype)
    state = spec.accumulator(column.dtype)

    def prefixes() -> Iterator[CellValue]:
        for i in range(len(column)):
            value = column.get(i)
            if value is None:
                yield None
            else:
                state.update(value)
                yield state.finish()

    return Column(prefixes(), spec.output_dtype(column.dtype))


def rank(column: Column, method: RankMethod, descending: bool) -> Column:
    validate_rank(method, descending)
    order = argsort((column,), descending=descending, nulls_last=True)
    valid = len(column) - column.null_count
    ranks: list[int | float | None] = [None] * len(column)
    start = dense = 0
    while start < valid:
        key = _distinct_key(column.get(order[start]))
        end = start + 1
        while end < valid and _distinct_key(column.get(order[end])) == key:
            end += 1
        dense += 1
        if method == "average":
            tied = (start + 1 + end) / 2
        elif method == "min":
            tied = start + 1
        elif method == "max":
            tied = end
        else:
            tied = dense
        for position in range(start, end):
            ranks[order[position]] = position + 1 if method == "ordinal" else tied
        start = end
    return Column(ranks, Float64 if method == "average" else Int64)


def shift(column: Column, n: int) -> Column:
    validate_shift(n)
    length = len(column)
    return _gather(column, [i - n if 0 <= i - n < length else None for i in range(length)])
