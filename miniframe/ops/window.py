"""Height-preserving operations on nullable columns."""

from collections import deque
from collections.abc import Iterator
from typing import Final, Literal, get_args

from ..column import Column
from ..dtype import CellValue, DType, Float64, Int64
from ..kernels.aggregate import Extreme, SlidingReduction, distinct_key, reduction_spec
from .join import gather
from .sort import argsort

type CumulativeOp = Literal["sum", "min", "max"]
type RollingOp = CumulativeOp | Literal["mean"]
type RankMethod = Literal["average", "min", "max", "dense", "ordinal"]

_RANK_METHODS: Final = get_args(RankMethod.__value__)


def resolve_min_periods(window_size: int, min_periods: int | None) -> int:
    if type(window_size) is not int or (min_periods is not None and type(min_periods) is not int):
        raise TypeError("window_size and min_periods must be built-in integers")
    if window_size < 1:
        raise ValueError("window_size must be positive")
    if min_periods is None:
        return window_size
    if not 0 <= min_periods <= window_size:
        raise ValueError("min_periods must be between zero and window_size")
    return min_periods


def rank_dtype(method: RankMethod) -> DType:
    return Float64 if method == "average" else Int64


def validate_rank(method: RankMethod, descending: bool) -> None:
    if method not in _RANK_METHODS:
        raise ValueError(f"unsupported ranking method: {method!r}")
    if type(descending) is not bool:
        raise TypeError("descending must be a bool")


def validate_shift(n: int) -> None:
    if type(n) is not int:
        raise TypeError("shift offset must be a built-in integer")


def _rolling_total(
    length: int, window_size: int, min_periods: int, state: SlidingReduction[CellValue]
) -> Iterator[CellValue]:
    for i in range(length):
        if i >= window_size:
            state.discard(i - window_size)
        state.add(i)
        yield state.finish() if state.count >= min_periods else None


def _rolling_extreme(
    column: Column, window_size: int, min_periods: int, state: Extreme
) -> Iterator[CellValue]:
    candidates: deque[int] = deque()
    count = 0
    empty = state.finish()
    for i in range(len(column)):
        if i >= window_size:
            count -= column.validity.get(i - window_size)
            if candidates and candidates[0] == i - window_size:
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
        yield column.get(candidates[0]) if candidates and count >= min_periods else empty


def rolling(column: Column, op: RollingOp, window_size: int, min_periods: int | None) -> Column:
    threshold = resolve_min_periods(window_size, min_periods)
    spec = reduction_spec(op, column.dtype)
    if spec.window is None:
        raise ValueError(f"unsupported rolling operation: {op!r}")
    state = spec.window(column)
    if isinstance(state, Extreme):
        values = _rolling_extreme(column, window_size, threshold, state)
    else:
        values = _rolling_total(len(column), window_size, threshold, state)
    return Column(values, spec.output_dtype(column.dtype))


def cumulative(column: Column, op: CumulativeOp) -> Column:
    spec = reduction_spec(op, column.dtype)
    state = spec.bind(column)()
    validity = column.validity

    def prefixes() -> Iterator[CellValue]:
        for i in range(len(column)):
            if validity.get(i):
                state.add(i)
                yield state.finish()
            else:
                yield None

    return Column(prefixes(), spec.output_dtype(column.dtype))


def rank(column: Column, method: RankMethod, descending: bool) -> Column:
    validate_rank(method, descending)
    order = argsort((column,), descending=descending, nulls_last=True)
    valid = len(column) - column.null_count
    ranks: list[int | float | None] = [None] * len(column)
    start = dense = 0
    while start < valid:
        key = distinct_key(column.get(order[start]))
        end = start + 1
        while end < valid and distinct_key(column.get(order[end])) == key:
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
    return Column(ranks, rank_dtype(method))


def shift(column: Column, n: int) -> Column:
    validate_shift(n)
    length = len(column)
    return gather(column, [i - n if 0 <= i - n < length else None for i in range(length)])
