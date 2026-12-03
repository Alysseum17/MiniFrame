"""Hash partitioning and streaming group reductions over prepared columns."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Self

from ..column import Column
from ..dtype import CellValue
from ..errors import ShapeError
from ..kernels.aggregate import _AggregateOp, _distinct_key, reduction_spec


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

    def scatter(self, results: Iterable[Column]) -> Column:
        """Restore one result per group row to input order using logical values."""
        values: list[CellValue] = [None] * self.height
        dtype = None
        for rows, result in zip(self.groups, results, strict=True):
            if len(result) != len(rows):
                raise ShapeError("partitioned window must return one value per group row")
            if dtype is None:
                dtype = result.dtype
            elif dtype is not result.dtype:
                raise ShapeError("partitioned window must return the same dtype for every group")
            for i, row in enumerate(rows):
                values[row] = result.get(i)
        if dtype is None:
            raise ShapeError("scatter requires at least one group")
        return Column(values, dtype)


def reduce_groups(
    operands: Mapping[str, tuple[_AggregateOp, Column]], partition: Partition
) -> dict[str, Column]:
    """Feed each group's operand rows to a fresh accumulator, one output row per group."""
    specs = {name: reduction_spec(op, column.dtype) for name, (op, column) in operands.items()}
    result = {}
    for name, spec in specs.items():
        column = operands[name][1]
        result[name] = Column(
            (
                spec.reduce_values(column.dtype, (column.get(row) for row in rows))
                for rows in partition.groups
            ),
            spec.output_dtype(column.dtype),
        )
    return result
