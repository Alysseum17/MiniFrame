"""Reduction contracts and accumulators over nullable logical values."""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from math import inf, isfinite, isnan, nan
from operator import lt
from typing import Literal, Protocol, cast

from ..column import Column
from ..dtype import CellValue, DType, Float64, Int64
from ..errors import SchemaError
from .arithmetic import checked_int64

type AggregateOp = Literal[
    "sum", "mean", "min", "max", "count", "len", "n_unique", "std", "var", "first", "last"
]
type _Number = int | float

_NAN_KEY = object()
_WELFORD_CONTEXT = Context(prec=50, rounding=ROUND_HALF_EVEN)


class _Accumulator(Protocol):
    """Accept one logical cell, including None, per update.

    Each reduction owns null handling, its empty result, and numerical precision.
    Finish reads the current result without resetting state and may be called repeatedly.
    Updates may continue after a successful finish. Each instance owns its mutable state.
    """

    def update(self, value: CellValue) -> None: ...
    def finish(self) -> CellValue: ...


class RemovableAccumulator(_Accumulator, Protocol):
    """Remove a previously supplied cell and track the number of valid cells."""

    count: int

    def remove(self, value: CellValue) -> None: ...


@dataclass(slots=True, kw_only=True)
class _IntegerTotal:
    is_mean: bool
    total: int = 0
    count: int = 0

    def update(self, value: CellValue) -> None:
        if value is not None:
            self.total += cast(int, value)
            self.count += 1

    def remove(self, value: CellValue) -> None:
        if value is not None:
            self.total -= cast(int, value)
            self.count -= 1

    def finish(self) -> int | float | None:
        if self.is_mean:
            return self.total / self.count if self.count else None
        return checked_int64(self.total)


@dataclass(slots=True, kw_only=True)
class _FloatTotal:
    """Finite cells sum to numerator / denominator, with a power-of-two denominator.

    The denominator covers every finite ratio seen so far, including removed cells.
    Count includes all current non-null cells. The separate nonfinite counts allow
    removing a NaN or infinity without affecting the exact finite total.
    """

    is_mean: bool
    numerator: int = 0
    denominator: int = 1
    count: int = 0
    nans: int = 0
    positive_inf: int = 0
    negative_inf: int = 0

    def update(self, value: CellValue, direction: int = 1) -> None:
        if value is None:
            return
        number = cast(float, value)
        self.count += direction
        if isfinite(number):
            numerator, denominator = number.as_integer_ratio()
            if denominator > self.denominator:
                self.numerator *= denominator // self.denominator
                self.denominator = denominator
            self.numerator += direction * numerator * (self.denominator // denominator)
        elif isnan(number):
            self.nans += direction
        elif number > 0:
            self.positive_inf += direction
        else:
            self.negative_inf += direction

    def remove(self, value: CellValue) -> None:
        self.update(value, -1)

    def finish(self) -> float | None:
        if self.nans or (self.positive_inf and self.negative_inf):
            return nan
        if self.positive_inf:
            return inf
        if self.negative_inf:
            return -inf
        if self.is_mean and self.count == 0:
            return None
        divisor = self.count if self.is_mean else 1
        try:
            return self.numerator / (self.denominator * divisor)
        except OverflowError:
            return inf if self.numerator > 0 else -inf


@dataclass(slots=True, kw_only=True)
class _Welford:
    """Own the 50-digit Decimal context for updates and sample-moment results."""

    std: bool
    count: int = 0
    mean: Decimal = Decimal(0)
    m2: Decimal = Decimal(0)
    _context: Context = field(default_factory=_WELFORD_CONTEXT.copy)

    def update(self, value: CellValue) -> None:
        self.extend((value,))

    def extend(self, values: Iterable[CellValue]) -> None:
        with localcontext(self._context):
            for number in cast(Iterable[_Number | None], values):
                if number is None:
                    continue
                self.count += 1
                if not isfinite(number):
                    self.m2 = Decimal("NaN")
                    continue
                x = +Decimal.from_float(number)
                delta = x - self.mean
                self.mean += delta / self.count
                self.m2 += delta * (x - self.mean)

    def finish(self) -> float | None:
        if self.count < 2:
            return None
        assert self.m2.is_nan() or self.m2 >= 0, "negative Welford sum of squared deviations"
        variance = self._context.divide(self.m2, self.count - 1)
        return float(self._context.sqrt(variance) if self.std else variance)


@dataclass(slots=True, kw_only=True)
class _Count:
    include_null: bool
    count: int = 0

    def update(self, value: CellValue) -> None:
        if self.include_null or value is not None:
            self.count += 1

    def finish(self) -> int:
        return self.count


@dataclass(slots=True)
class _Distinct:
    seen: set[object] = field(default_factory=set)

    def update(self, value: CellValue) -> None:
        self.seen.add(distinct_key(value))

    def finish(self) -> int:
        return len(self.seen)


@dataclass(slots=True, kw_only=True)
class _Endpoint:
    first: bool
    initialized: bool = False
    value: CellValue = None

    def update(self, value: CellValue) -> None:
        if not self.first or not self.initialized:
            self.value = value
            self.initialized = True

    def finish(self) -> CellValue:
        return self.value


def _float_order(value: float) -> tuple[bool, float]:
    return isnan(value), value


@dataclass(slots=True, kw_only=True)
class Extreme:
    maximum: bool
    value: CellValue = None

    def dominates(self, value: _Number | str, previous: _Number | str) -> bool:
        """Compare strictly so the first observation wins ties, including signed zero."""
        if isinstance(value, float):
            incoming, current = _float_order(value), _float_order(cast(float, previous))
            return incoming > current if self.maximum else incoming < current
        return lt(previous, value) if self.maximum else lt(value, previous)

    def update(self, value: CellValue) -> None:
        if value is not None and (self.value is None or self.dominates(value, self.value)):
            self.value = value

    def finish(self) -> CellValue:
        return self.value


@dataclass(frozen=True, slots=True)
class ReductionSpec:
    """Define supported dtypes, result dtype and fresh state, including its empty result."""

    accepted: frozenset[DType]
    result: DType | Literal["input"]
    accumulator: Callable[[DType], _Accumulator]
    column_fast_path: Callable[[Column], CellValue] | None = None

    def output_dtype(self, dtype: DType) -> DType:
        return dtype if self.result == "input" else self.result

    def reduce(self, column: Column) -> CellValue:
        if self.column_fast_path is not None:
            return self.column_fast_path(column)
        state = self.accumulator(column.dtype)
        if isinstance(state, _IntegerTotal):
            state.total = sum(cast(Iterator[int], _valid_numeric_values(column)))
            state.count = len(column) - column.null_count
            return state.finish()
        return _fold(state, _column_values(column))

    def reduce_values(self, dtype: DType, values: Iterable[CellValue]) -> CellValue:
        return _fold(self.accumulator(dtype), values)


def _fold(state: _Accumulator, values: Iterable[CellValue]) -> CellValue:
    if isinstance(state, _Welford):
        state.extend(values)
    else:
        for value in values:
            state.update(value)
    return state.finish()


_ALL_DTYPES = frozenset(DType)
_NUMERIC_DTYPES = frozenset(dtype for dtype in DType if dtype.is_numeric)


def _total(dtype: DType, *, is_mean: bool) -> RemovableAccumulator:
    return _IntegerTotal(is_mean=is_mean) if dtype is Int64 else _FloatTotal(is_mean=is_mean)


def _valid_numeric_values(column: Column) -> Iterator[_Number]:
    values = column.numeric_storage()
    if column.null_count == 0:
        yield from values
    else:
        for i, value in enumerate(values):
            if column.validity.get(i):
                yield value


def _column_values(column: Column) -> Iterator[CellValue]:
    if column.dtype.is_numeric and column.null_count == 0:
        yield from column.numeric_storage()
    else:
        for i in range(len(column)):
            yield column.get(i)


_REDUCTION_SPECS: dict[AggregateOp, ReductionSpec] = {
    "sum": ReductionSpec(_NUMERIC_DTYPES, "input", lambda dtype: _total(dtype, is_mean=False)),
    "mean": ReductionSpec(_NUMERIC_DTYPES, Float64, lambda dtype: _total(dtype, is_mean=True)),
    "min": ReductionSpec(_ALL_DTYPES, "input", lambda _: Extreme(maximum=False)),
    "max": ReductionSpec(_ALL_DTYPES, "input", lambda _: Extreme(maximum=True)),
    "count": ReductionSpec(
        _ALL_DTYPES, Int64, lambda _: _Count(include_null=False), lambda c: len(c) - c.null_count
    ),
    "len": ReductionSpec(_ALL_DTYPES, Int64, lambda _: _Count(include_null=True), len),
    "n_unique": ReductionSpec(_ALL_DTYPES, Int64, lambda _: _Distinct()),
    "std": ReductionSpec(_NUMERIC_DTYPES, Float64, lambda _: _Welford(std=True)),
    "var": ReductionSpec(_NUMERIC_DTYPES, Float64, lambda _: _Welford(std=False)),
    "first": ReductionSpec(
        _ALL_DTYPES,
        "input",
        lambda _: _Endpoint(first=True),
        lambda c: c.get(0) if len(c) else None,
    ),
    "last": ReductionSpec(
        _ALL_DTYPES,
        "input",
        lambda _: _Endpoint(first=False),
        lambda c: c.get(len(c) - 1) if len(c) else None,
    ),
}


def reduction_spec(op: AggregateOp, dtype: DType) -> ReductionSpec:
    spec = _REDUCTION_SPECS[op]
    if dtype not in spec.accepted:
        raise SchemaError(f"{op} requires a numeric operand, got {dtype.value}")
    return spec


def _reduce_column(column: Column, op: AggregateOp) -> CellValue:
    if not isinstance(column, Column):
        raise TypeError("expected a Column")
    return reduction_spec(op, column.dtype).reduce(column)


def aggregate_sum(column: Column) -> int | float:
    """Sum valid numeric cells, returning typed zero when empty and checking final Int64 totals."""
    return cast(int | float, _reduce_column(column, "sum"))


def aggregate_mean(column: Column) -> float | None:
    """Return the mean of valid numeric cells, or None when there are none."""
    return cast(float | None, _reduce_column(column, "mean"))


def aggregate_min(column: Column) -> CellValue:
    """Return the first minimum valid value, ordering NaN above all numbers."""
    return _reduce_column(column, "min")


def aggregate_max(column: Column) -> CellValue:
    """Return the first maximum valid value, ordering NaN above all numbers."""
    return _reduce_column(column, "max")


def aggregate_count(column: Column) -> int:
    """Count non-null positions using column metadata."""
    return cast(int, _reduce_column(column, "count"))


def aggregate_len(column: Column) -> int:
    """Count all positions, including nulls."""
    return cast(int, _reduce_column(column, "len"))


def distinct_key(value: CellValue) -> object:
    """Return the hashable key shared by grouping, joins, windows and distinct counts.

    Every NaN maps to one key. Null stays None, and -0.0 equals 0.0 as a float key.
    """
    return _NAN_KEY if isinstance(value, float) and isnan(value) else value


def distinct_indices(columns: tuple[Column, ...], height: int) -> list[int]:
    if not columns:
        return [0] if height else []
    seen = set()
    indices = []
    for i in range(height):
        key = tuple(distinct_key(column.get(i)) for column in columns)
        if key not in seen:
            seen.add(key)
            indices.append(i)
    return indices


def aggregate_n_unique(column: Column) -> int:
    """Count distinct values, counting null and NaN once each when present."""
    return cast(int, _reduce_column(column, "n_unique"))


def aggregate_var(column: Column) -> float | None:
    """Return sample variance (ddof=1), with NaN for samples containing nonfinite values."""
    return cast(float | None, _reduce_column(column, "var"))


def aggregate_std(column: Column) -> float | None:
    """Return sample standard deviation with the square root taken before Float64 rounding."""
    return cast(float | None, _reduce_column(column, "std"))


def aggregate_first(column: Column) -> CellValue:
    """Return the first position, including null, or None for an empty column."""
    return _reduce_column(column, "first")


def aggregate_last(column: Column) -> CellValue:
    """Return the last position, including null, or None for an empty column."""
    return _reduce_column(column, "last")
