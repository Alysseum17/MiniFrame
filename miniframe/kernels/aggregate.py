"""Reduction contracts and accumulators over nullable logical values."""

from array import array
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from itertools import compress
from math import inf, isfinite, isnan, nan
from operator import lt
from typing import Literal, Protocol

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


class Accumulator[T, R](Protocol):
    """Fold nullable cells of type T, one None or T per update, into a result of type R.

    Each reduction owns null handling, its empty result, and numerical precision.
    Finish reads the current result without resetting state and may be called repeatedly.
    Updates may continue after a successful finish. Each instance owns its mutable state.
    """

    def update(self, value: T | None, /) -> None: ...
    def extend(self, values: Iterable[T | None], /) -> None: ...
    def finish(self) -> R: ...


class RemovableAccumulator[T, R](Accumulator[T, R], Protocol):
    """Remove a previously supplied cell and track the number of valid cells."""

    @property
    def count(self) -> int: ...
    def remove(self, value: T | None, /) -> None: ...


class _Updates[T](Protocol):
    def update(self, value: T | None, /) -> None: ...


class _Fold[T]:
    """Extend by updating once per cell, in order."""

    __slots__ = ()

    def extend(self: _Updates[T], values: Iterable[T | None]) -> None:
        for value in values:
            self.update(value)


@dataclass(slots=True, kw_only=True)
class _IntegerTotal[R](_Fold[int]):
    """Keep an exact Python int total; result checks bounds or divides only when finishing."""

    result: Callable[[_IntegerTotal[R]], R]
    total: int = 0
    count: int = 0

    def update(self, value: int | None) -> None:
        if value is not None:
            self.total += value
            self.count += 1

    def remove(self, value: int | None) -> None:
        if value is not None:
            self.total -= value
            self.count -= 1

    def absorb(self, valid: Iterable[int], count: int) -> None:
        """Add count valid cells at once, as the same number of updates would."""
        self.total += sum(valid)
        self.count += count

    def finish(self) -> R:
        return self.result(self)


def _integer_sum(state: _IntegerTotal[int]) -> int:
    return checked_int64(state.total)


def _integer_mean(state: _IntegerTotal[float | None]) -> float | None:
    return state.total / state.count if state.count else None


@dataclass(slots=True, kw_only=True)
class _FloatTotal[R](_Fold[float]):
    """Finite cells sum to numerator / denominator, with a power-of-two denominator.

    The denominator covers every finite ratio seen so far, including removed cells.
    Count includes all current non-null cells. The separate nonfinite counts allow
    removing a NaN or infinity without affecting the exact finite total.
    """

    result: Callable[[_FloatTotal[R]], R]
    numerator: int = 0
    denominator: int = 1
    count: int = 0
    nans: int = 0
    positive_inf: int = 0
    negative_inf: int = 0

    def update(self, value: float | None, direction: int = 1) -> None:
        if value is None:
            return
        self.count += direction
        if isfinite(value):
            numerator, denominator = value.as_integer_ratio()
            if denominator > self.denominator:
                self.numerator *= denominator // self.denominator
                self.denominator = denominator
            self.numerator += direction * numerator * (self.denominator // denominator)
        elif isnan(value):
            self.nans += direction
        elif value > 0:
            self.positive_inf += direction
        else:
            self.negative_inf += direction

    def remove(self, value: float | None) -> None:
        self.update(value, -1)

    def ratio(self, divisor: int) -> float:
        """Round the current total divided by divisor once, after nonfinite cells."""
        if self.nans or (self.positive_inf and self.negative_inf):
            return nan
        if self.positive_inf:
            return inf
        if self.negative_inf:
            return -inf
        try:
            return self.numerator / (self.denominator * divisor)
        except OverflowError:
            return inf if self.numerator > 0 else -inf

    def finish(self) -> R:
        return self.result(self)


def _float_sum(state: _FloatTotal[float]) -> float:
    return state.ratio(1)


def _float_mean(state: _FloatTotal[float | None]) -> float | None:
    return state.ratio(state.count) if state.count else None


@dataclass(slots=True, kw_only=True)
class _Welford:
    """Own the 50-digit Decimal context for updates and sample-moment results."""

    std: bool
    count: int = 0
    mean: Decimal = Decimal(0)
    m2: Decimal = Decimal(0)
    _context: Context = field(default_factory=_WELFORD_CONTEXT.copy)

    def update(self, value: _Number | None) -> None:
        self.extend((value,))

    def extend(self, values: Iterable[_Number | None]) -> None:
        with localcontext(self._context):
            for number in values:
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
class _Count(_Fold[CellValue]):
    include_null: bool
    count: int = 0

    def update(self, value: CellValue) -> None:
        if self.include_null or value is not None:
            self.count += 1

    def finish(self) -> int:
        return self.count


@dataclass(slots=True)
class _Distinct(_Fold[CellValue]):
    seen: set[object] = field(default_factory=set)

    def update(self, value: CellValue) -> None:
        self.seen.add(distinct_key(value))

    def finish(self) -> int:
        return len(self.seen)


@dataclass(slots=True, kw_only=True)
class _Endpoint(_Fold[CellValue]):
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
class Extreme(_Fold[CellValue]):
    maximum: bool
    value: CellValue = None

    def dominates(self, value: _Number | str, previous: _Number | str) -> bool:
        """Compare strictly so the first observation wins ties, including signed zero.

        Both operands come from one column, so they are both floats or neither is.
        """
        if isinstance(value, float) and isinstance(previous, float):
            incoming, current = _float_order(value), _float_order(previous)
            return incoming > current if self.maximum else incoming < current
        return lt(previous, value) if self.maximum else lt(value, previous)

    def update(self, value: CellValue) -> None:
        if value is not None and (self.value is None or self.dominates(value, self.value)):
            self.value = value

    def finish(self) -> CellValue:
        return self.value


@dataclass(frozen=True, slots=True)
class _Cells[T]:
    """Read the logical cells of one column as T or None, by row or all in order."""

    read: Callable[[int], T | None]
    every: Callable[[], Iterable[T | None]]


def _stored_cells[N: (int, float)](column: Column, values: array[N]) -> _Cells[N]:
    if not column.null_count:
        return _Cells(values.__getitem__, lambda: values)
    validity = column.validity

    def read(row: int) -> N | None:
        return values[row] if validity.get(row) else None

    return _Cells(read, lambda: map(read, range(len(values))))


def _number_cells(column: Column) -> _Cells[_Number]:
    """Read Int64 cells as int and any other column as Float64, through checked storage."""
    if column.dtype is Int64:
        return _stored_cells(column, column.int64_storage())
    return _stored_cells(column, column.float64_storage())


def _logical_cells(column: Column) -> _Cells[CellValue]:
    if column.dtype.is_numeric:
        return _number_cells(column)
    return _Cells(column.get, lambda: map(column.get, range(len(column))))


def _valid_int64(column: Column) -> Iterable[int]:
    values = column.int64_storage()
    if not column.null_count:
        return values
    return compress(values, map(column.validity.get, range(len(values))))


class Reduction[R](Protocol):
    """A fresh state reading one column's cells by row position."""

    def add(self, row: int, /) -> None: ...
    def extend(self, rows: Iterable[int], /) -> None: ...
    def extend_column(self) -> None: ...
    def finish(self) -> R: ...


class SlidingReduction[R](Reduction[R], Protocol):
    """Also remove a previously added row and count the valid rows currently added."""

    @property
    def count(self) -> int: ...
    def discard(self, row: int, /) -> None: ...


@dataclass(frozen=True, slots=True)
class _Feed[T, R]:
    """Pair a state with cells of the type it accepts, so rows reach it without casts."""

    state: Accumulator[T, R]
    cells: _Cells[T]

    def add(self, row: int) -> None:
        self.state.update(self.cells.read(row))

    def extend(self, rows: Iterable[int]) -> None:
        self.state.extend(map(self.cells.read, rows))

    def extend_column(self) -> None:
        self.state.extend(self.cells.every())

    def finish(self) -> R:
        return self.state.finish()


@dataclass(frozen=True, slots=True)
class _SlidingFeed[T, R](_Feed[T, R]):
    state: RemovableAccumulator[T, R]

    @property
    def count(self) -> int:
        return self.state.count

    def discard(self, row: int) -> None:
        self.state.remove(self.cells.read(row))


@dataclass(frozen=True, slots=True)
class _IntegerFeed[R](_SlidingFeed[int, R]):
    state: _IntegerTotal[R]
    column: Column

    def extend_column(self) -> None:
        """Sum valid storage directly, taking the valid count from column metadata."""
        self.state.absorb(_valid_int64(self.column), len(self.column) - self.column.null_count)


type _Bind[R] = Callable[[Column], Callable[[], Reduction[R]]]


@dataclass(frozen=True, slots=True)
class ReductionSpec[R]:
    """Define supported dtypes, result dtype and fresh state, including its empty result.

    Bind prepares typed cells of a column once and returns a factory of independent states.
    Window, when present, gives the one state that rolling windows slide over a column.
    """

    name: AggregateOp
    accepted: frozenset[DType]
    result: DType | Literal["input"]
    bind: _Bind[R]
    window: Callable[[Column], SlidingReduction[R] | Extreme] | None = None
    column_fast_path: Callable[[Column], R] | None = None

    def output_dtype(self, dtype: DType) -> DType:
        return dtype if self.result == "input" else self.result

    def check(self, dtype: DType) -> None:
        if dtype not in self.accepted:
            raise SchemaError(f"{self.name} requires a numeric operand, got {dtype.value}")

    def reduce(self, column: Column) -> R:
        if self.column_fast_path is not None:
            return self.column_fast_path(column)
        state = self.bind(column)()
        state.extend_column()
        return state.finish()


def fold_rows[R](state: Reduction[R], rows: Iterable[int]) -> R:
    """Add rows to a fresh state in order and return its result."""
    state.extend(rows)
    return state.finish()


_ALL_DTYPES = frozenset(DType)
_NUMERIC_DTYPES = frozenset(dtype for dtype in DType if dtype.is_numeric)


def _total_spec[I, F](
    name: AggregateOp,
    result: DType | Literal["input"],
    integer: Callable[[_IntegerTotal[I]], I],
    floating: Callable[[_FloatTotal[F]], F],
) -> ReductionSpec[I | F]:
    def bind(column: Column) -> Callable[[], SlidingReduction[I | F]]:
        if column.dtype is Int64:
            cells = _stored_cells(column, column.int64_storage())
            return lambda: _IntegerFeed(_IntegerTotal(result=integer), cells, column)
        floats = _stored_cells(column, column.float64_storage())
        return lambda: _SlidingFeed(_FloatTotal(result=floating), floats)

    return ReductionSpec(name, _NUMERIC_DTYPES, result, bind, window=lambda column: bind(column)())


def _logical[R](state: Callable[[], Accumulator[CellValue, R]]) -> _Bind[R]:
    def bind(column: Column) -> Callable[[], Reduction[R]]:
        cells = _logical_cells(column)
        return lambda: _Feed(state(), cells)

    return bind


def _moments(*, std: bool) -> _Bind[float | None]:
    def bind(column: Column) -> Callable[[], Reduction[float | None]]:
        cells = _number_cells(column)
        return lambda: _Feed(_Welford(std=std), cells)

    return bind


def _extreme_spec(name: AggregateOp, *, maximum: bool) -> ReductionSpec[CellValue]:
    def state() -> Extreme:
        return Extreme(maximum=maximum)

    return ReductionSpec(name, _ALL_DTYPES, "input", _logical(state), window=lambda _: state())


_SUM = _total_spec("sum", "input", _integer_sum, _float_sum)
_MEAN = _total_spec("mean", Float64, _integer_mean, _float_mean)
_MIN = _extreme_spec("min", maximum=False)
_MAX = _extreme_spec("max", maximum=True)
_COUNT = ReductionSpec(
    "count",
    _ALL_DTYPES,
    Int64,
    _logical(lambda: _Count(include_null=False)),
    column_fast_path=lambda c: len(c) - c.null_count,
)
_LEN = ReductionSpec(
    "len", _ALL_DTYPES, Int64, _logical(lambda: _Count(include_null=True)), column_fast_path=len
)
_N_UNIQUE = ReductionSpec("n_unique", _ALL_DTYPES, Int64, _logical(_Distinct))
_STD = ReductionSpec("std", _NUMERIC_DTYPES, Float64, _moments(std=True))
_VAR = ReductionSpec("var", _NUMERIC_DTYPES, Float64, _moments(std=False))
_FIRST = ReductionSpec(
    "first",
    _ALL_DTYPES,
    "input",
    _logical(lambda: _Endpoint(first=True)),
    column_fast_path=lambda c: c.get(0) if len(c) else None,
)
_LAST = ReductionSpec(
    "last",
    _ALL_DTYPES,
    "input",
    _logical(lambda: _Endpoint(first=False)),
    column_fast_path=lambda c: c.get(len(c) - 1) if len(c) else None,
)

_REDUCTION_SPECS: dict[AggregateOp, ReductionSpec[CellValue]] = {
    spec.name: spec
    for spec in (_SUM, _MEAN, _MIN, _MAX, _COUNT, _LEN, _N_UNIQUE, _STD, _VAR, _FIRST, _LAST)
}


def reduction_spec(op: AggregateOp, dtype: DType) -> ReductionSpec[CellValue]:
    spec = _REDUCTION_SPECS[op]
    spec.check(dtype)
    return spec


def _reduce_column[R](column: Column, spec: ReductionSpec[R]) -> R:
    if not isinstance(column, Column):
        raise TypeError("expected a Column")
    spec.check(column.dtype)
    return spec.reduce(column)


def aggregate_sum(column: Column) -> int | float:
    """Sum valid numeric cells, returning typed zero when empty and checking final Int64 totals."""
    return _reduce_column(column, _SUM)


def aggregate_mean(column: Column) -> float | None:
    """Return the mean of valid numeric cells, or None when there are none."""
    return _reduce_column(column, _MEAN)


def aggregate_min(column: Column) -> CellValue:
    """Return the first minimum valid value, ordering NaN above all numbers."""
    return _reduce_column(column, _MIN)


def aggregate_max(column: Column) -> CellValue:
    """Return the first maximum valid value, ordering NaN above all numbers."""
    return _reduce_column(column, _MAX)


def aggregate_count(column: Column) -> int:
    """Count non-null positions using column metadata."""
    return _reduce_column(column, _COUNT)


def aggregate_len(column: Column) -> int:
    """Count all positions, including nulls."""
    return _reduce_column(column, _LEN)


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
    return _reduce_column(column, _N_UNIQUE)


def aggregate_var(column: Column) -> float | None:
    """Return sample variance (ddof=1), with NaN for samples containing nonfinite values."""
    return _reduce_column(column, _VAR)


def aggregate_std(column: Column) -> float | None:
    """Return sample standard deviation with the square root taken before Float64 rounding."""
    return _reduce_column(column, _STD)


def aggregate_first(column: Column) -> CellValue:
    """Return the first position, including null, or None for an empty column."""
    return _reduce_column(column, _FIRST)


def aggregate_last(column: Column) -> CellValue:
    """Return the last position, including null, or None for an empty column."""
    return _reduce_column(column, _LAST)
