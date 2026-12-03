"""Hash partitioning and streaming group reductions over prepared columns."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import localcontext
from functools import partial
from typing import Protocol, Self, cast

from ..column import Column, _Scalar
from ..dtype import Boolean, DType, Float64, Int64
from ..errors import SchemaError, ShapeError
from ..kernels.aggregate import (
    _WELFORD_CONTEXT,
    _AggregateOp,
    _distinct_key,
    _float_order,
    _FloatTotal,
    _Welford,
)
from ..kernels.arithmetic import _checked_int64


class _Accumulator(Protocol):
    def update(self, value: _Scalar) -> None: ...
    def finish(self) -> _Scalar: ...


@dataclass(slots=True)
class _IntegerTotal:
    mean: bool
    total: int = 0
    count: int = 0

    def update(self, value: _Scalar) -> None:
        if value is not None:
            total = self.total + cast(int, value)
            self.total = total if self.mean else _checked_int64(total)
            self.count += 1

    def finish(self) -> int | float | None:
        if self.mean:
            return self.total / self.count if self.count else None
        return self.total


@dataclass(slots=True)
class _FloatReduction:
    mean: bool
    total: _FloatTotal = field(default_factory=_FloatTotal)
    count: int = 0

    def update(self, value: _Scalar) -> None:
        if value is not None:
            self.total.update(cast(float, value))
            self.count += 1

    def finish(self) -> float | None:
        if self.mean and self.count == 0:
            return None
        return self.total.divided_by(self.count if self.mean else 1)


@dataclass(slots=True)
class _Moments:
    std: bool
    state: _Welford = field(default_factory=_Welford)

    def update(self, value: _Scalar) -> None:
        if value is not None:
            self.state.update(cast(int | float, value))

    def finish(self) -> float | None:
        variance = self.state.sample_variance()
        if variance is None:
            return None
        return float(variance.sqrt() if self.std else variance)


@dataclass(slots=True)
class _Count:
    include_null: bool
    count: int = 0

    def update(self, value: _Scalar) -> None:
        if self.include_null or value is not None:
            self.count += 1

    def finish(self) -> int:
        return self.count


@dataclass(slots=True)
class _Distinct:
    seen: set[object] = field(default_factory=set)

    def update(self, value: _Scalar) -> None:
        self.seen.add(_distinct_key(value))

    def finish(self) -> int:
        return len(self.seen)


@dataclass(slots=True)
class _Endpoint:
    first: bool
    initialized: bool = False
    value: _Scalar = None

    def update(self, value: _Scalar) -> None:
        if not self.first or not self.initialized:
            self.value = value
            self.initialized = True

    def finish(self) -> _Scalar:
        return self.value


@dataclass(slots=True)
class _Extreme:
    maximum: bool
    value: _Scalar = None

    def update(self, value: _Scalar) -> None:
        if value is None:
            return
        current = self.value
        if current is None:
            self.value = value
            return
        if isinstance(value, float):
            incoming, previous = _float_order(value), _float_order(cast(float, current))
            replace = incoming > previous if self.maximum else incoming < previous
        else:
            replace = value > current if self.maximum else value < current
        if replace:
            self.value = value

    def finish(self) -> _Scalar:
        return self.value


def _reduction(op: _AggregateOp, dtype: DType) -> tuple[DType, Callable[[], _Accumulator]]:
    if op in ("sum", "mean", "var", "std") and not dtype.is_numeric:
        raise SchemaError(f"{op} requires a numeric operand")
    if op in ("sum", "mean"):
        factory = _IntegerTotal if dtype is Int64 else _FloatReduction
        return (Float64 if op == "mean" else dtype), partial(factory, op == "mean")
    if op in ("var", "std"):
        return Float64, partial(_Moments, op == "std")
    if op in ("min", "max"):
        if dtype is Boolean:
            raise SchemaError("Boolean does not support ordering")
        return dtype, partial(_Extreme, op == "max")
    if op in ("first", "last"):
        return dtype, partial(_Endpoint, op == "first")
    if op == "n_unique":
        return Int64, _Distinct
    return Int64, partial(_Count, op == "len")


@dataclass(frozen=True, slots=True)
class Partition:
    """Rows grouped by key, with groups numbered by first occurrence.

    group_ids holds one number per input row, from zero to len(groups) - 1 without gaps.
    groups[g] holds every row numbered g, in increasing input order, so each row belongs
    to exactly one group and every group is nonempty. First rows increase with the group
    number. An empty input has no groups.
    """

    group_ids: tuple[int, ...]
    groups: tuple[tuple[int, ...], ...]

    @classmethod
    def from_keys(cls, keys: Sequence[Column], height: int) -> Self:
        """Hash composite keys in one pass. Nulls, NaNs, and signed zeros each share a group."""
        if not keys or any(len(column) != height for column in keys):
            raise ShapeError("a partition requires grouping keys of the frame height")
        numbers: dict[tuple[object, ...], int] = {}
        group_ids: list[int] = []
        groups: list[list[int]] = []
        for row in range(height):
            key = tuple(_distinct_key(column.get(row)) for column in keys)
            group = numbers.setdefault(key, len(groups))
            if group == len(groups):
                groups.append([])
            groups[group].append(row)
            group_ids.append(group)
        return cls(tuple(group_ids), tuple(map(tuple, groups)))

    @property
    def height(self) -> int:
        return len(self.group_ids)

    @property
    def first_rows(self) -> tuple[int, ...]:
        return tuple(rows[0] for rows in self.groups)

    def broadcast(self, reduced: Column) -> Column:
        """Repeat each group's value at the group's input rows."""
        return reduced.take(self.group_ids)


def _fold(state: _Accumulator, column: Column, rows: Sequence[int]) -> _Scalar:
    for row in rows:
        state.update(column.get(row))
    return state.finish()


def reduce_groups(
    operands: Mapping[str, tuple[_AggregateOp, Column]], partition: Partition
) -> dict[str, Column]:
    """Feed each group's operand rows to a fresh accumulator, one output row per group."""
    reductions = {name: _reduction(op, column.dtype) for name, (op, column) in operands.items()}
    result = {}
    with localcontext(_WELFORD_CONTEXT):
        for name, (dtype, factory) in reductions.items():
            column = operands[name][1]
            result[name] = Column(
                (_fold(factory(), column, rows) for rows in partition.groups), dtype
            )
    return result
