"""Deferred counterparts of the DataFrame transformations."""

from collections.abc import Mapping, Sequence
from typing import Self

from ..expr import Expr, walk
from ..frame import DataFrame, check_grouping_keys, check_sequence, check_slice_length
from ..ops.join import JoinMode, KeyNames
from .explain import explain
from .optimizer import optimize_plan
from .plan import (
    Drop,
    DropNulls,
    Filter,
    Flags,
    GroupAggregate,
    Join,
    Names,
    Operands,
    Plan,
    Rename,
    Select,
    Slice,
    Sort,
    Source,
    Unique,
    VStack,
    WithColumns,
    execute,
)


def _expression(expr: Expr) -> Expr:
    for _ in walk(expr):
        pass
    return expr


def _operands(items: Sequence[str | Expr]) -> Operands:
    return tuple(item if isinstance(item, str) else _expression(item) for item in items)


def _subset(subset: Sequence[str] | None) -> Names | None:
    if subset is None:
        return None
    check_sequence(subset)
    return tuple(subset)


def _join_keys(keys: KeyNames | None) -> Names | None:
    if keys is None:
        return None
    if isinstance(keys, str):
        return (keys,)
    if not isinstance(keys, Sequence) or isinstance(keys, (bytes, bytearray)):
        raise TypeError("join keys must be a name or sequence of names")
    return tuple(keys)


def _flags(value: bool | Sequence[bool], name: str) -> Flags:
    if isinstance(value, bool):
        return value
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise TypeError(f"{name} must be a bool or a sequence of bools")
    return tuple(value)


def _input_plan(other: LazyFrame | DataFrame) -> Plan:
    if isinstance(other, LazyFrame):
        return other._plan
    if isinstance(other, DataFrame):
        return Source(other)
    raise TypeError("other must be a LazyFrame or a DataFrame")


class LazyFrame:
    """A deferred query over immutable frames, built with the DataFrame transformations.

    Each method returns a new query that shares its input's plan, without evaluating anything.
    Building a query snapshots its arguments. Arguments that cannot form a plan raise TypeError
    or ValueError at once: containers, expressions, operands of join and vstack, row counts and
    grouping keys. All other errors are those of the DataFrame methods, raised by collect.
    """

    __slots__ = ("_plan",)

    def __init__(self, frame: DataFrame) -> None:
        if not isinstance(frame, DataFrame):
            raise TypeError("frame must be a DataFrame")
        self._plan: Plan = Source(frame)

    @classmethod
    def _from_plan(cls, plan: Plan) -> Self:
        result = cls.__new__(cls)
        result._plan = plan
        return result

    def select(self, *exprs: str | Expr) -> Self:
        return self._from_plan(Select(self._plan, _operands(exprs)))

    def with_columns(self, *exprs: str | Expr) -> Self:
        return self._from_plan(WithColumns(self._plan, _operands(exprs)))

    def filter(self, predicate: Expr) -> Self:
        return self._from_plan(Filter(self._plan, _expression(predicate)))

    def sort(
        self,
        by: str | Expr | Sequence[str | Expr],
        *,
        descending: bool | Sequence[bool] = False,
        nulls_last: bool | Sequence[bool] = False,
    ) -> Self:
        keys = (by,) if isinstance(by, (str, Expr)) else by
        check_sequence(keys)
        directions, placements = _flags(descending, "descending"), _flags(nulls_last, "nulls_last")
        return self._from_plan(Sort(self._plan, _operands(keys), directions, placements))

    def group_by(self, *keys: str | Expr) -> LazyGroupBy:
        return LazyGroupBy(self, keys)

    def join(
        self,
        other: LazyFrame | DataFrame,
        *,
        on: KeyNames | None = None,
        left_on: KeyNames | None = None,
        right_on: KeyNames | None = None,
        how: JoinMode = "inner",
        suffix: str = "_right",
    ) -> Self:
        right = _input_plan(other)
        keys = _join_keys(on), _join_keys(left_on), _join_keys(right_on)
        return self._from_plan(Join(self._plan, right, *keys, how, suffix))

    def drop(self, *names: str) -> Self:
        return self._from_plan(Drop(self._plan, names))

    def rename(self, mapping: Mapping[str, str]) -> Self:
        if not isinstance(mapping, Mapping):
            raise TypeError("rename requires a mapping")
        return self._from_plan(Rename(self._plan, tuple(mapping.items())))

    def head(self, n: int = 5) -> Self:
        check_slice_length(n)
        return self._from_plan(Slice(self._plan, n, tail=False))

    def tail(self, n: int = 5) -> Self:
        check_slice_length(n)
        return self._from_plan(Slice(self._plan, n, tail=True))

    def unique(self, subset: Sequence[str] | None = None) -> Self:
        return self._from_plan(Unique(self._plan, _subset(subset)))

    def drop_nulls(self, subset: Sequence[str] | None = None) -> Self:
        return self._from_plan(DropNulls(self._plan, _subset(subset)))

    def vstack(self, other: LazyFrame | DataFrame) -> Self:
        return self._from_plan(VStack(self._plan, _input_plan(other)))

    def _selected_plan(self, optimize: bool) -> Plan:
        if type(optimize) is not bool:
            raise TypeError("optimize must be a bool")
        return optimize_plan(self._plan) if optimize else self._plan

    def collect(self, *, optimize: bool = True) -> DataFrame:
        """Execute the query through the DataFrame methods.

        Every call executes the whole plan again and leaves it unchanged, also on failure. With
        optimize=False operations run in the order they were built. Optimization folds constant
        expressions, merges filters that cannot fail and moves them towards the sources, and
        drops unneeded columns early. Both modes give the same result or the same error.
        """
        return execute(self._selected_plan(optimize))

    def explain(self, *, optimize: bool = True) -> str:
        """Describe the original or optimized plan as an indented tree.

        No operation on source data runs. Optimization may evaluate constants, and constants that
        fail stay in the plan for collect to report.
        """
        return explain(self._selected_plan(optimize))


class LazyGroupBy:
    """A deferred grouping, completed by agg."""

    __slots__ = ("_frame", "_keys")

    def __init__(self, frame: LazyFrame, keys: tuple[str | Expr, ...]) -> None:
        check_grouping_keys(keys)
        self._frame = frame
        self._keys = _operands(keys)

    def agg(self, *exprs: Expr) -> LazyFrame:
        """Defer GroupBy.agg. Non-expressions raise TypeError at once."""
        if any(not isinstance(expr, Expr) for expr in exprs):
            raise TypeError("expected an aggregate expression")
        reductions = tuple(map(_expression, exprs))
        return self._frame._from_plan(GroupAggregate(self._frame._plan, self._keys, reductions))
