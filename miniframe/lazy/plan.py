"""Immutable logical plan nodes and their execution through the eager API."""

from dataclasses import dataclass

from ..expr import Expr, is_column_name
from ..frame import DataFrame, check_rename_names
from ..ops.join import JoinMode

type Operands = tuple[str | Expr, ...]
type Names = tuple[str, ...]
type Flags = bool | tuple[bool, ...]
type Plan = (
    Source
    | Select
    | WithColumns
    | Filter
    | Sort
    | GroupAggregate
    | Join
    | Drop
    | Rename
    | Slice
    | Unique
    | DropNulls
    | VStack
)


@dataclass(frozen=True, slots=True, eq=False)
class Source:
    frame: DataFrame


@dataclass(frozen=True, slots=True, eq=False)
class Select:
    child: Plan
    exprs: Operands


@dataclass(frozen=True, slots=True, eq=False)
class WithColumns:
    child: Plan
    exprs: Operands


@dataclass(frozen=True, slots=True, eq=False)
class Filter:
    child: Plan
    predicate: Expr


@dataclass(frozen=True, slots=True, eq=False)
class Sort:
    child: Plan
    by: Operands
    descending: Flags
    nulls_last: Flags


@dataclass(frozen=True, slots=True, eq=False)
class GroupAggregate:
    child: Plan
    keys: Operands
    exprs: tuple[Expr, ...]


@dataclass(frozen=True, slots=True, eq=False)
class Join:
    left: Plan
    right: Plan
    on: Names | None
    left_on: Names | None
    right_on: Names | None
    how: JoinMode
    suffix: str


@dataclass(frozen=True, slots=True, eq=False)
class Drop:
    child: Plan
    names: Names


@dataclass(frozen=True, slots=True, eq=False)
class Rename:
    child: Plan
    pairs: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True, eq=False)
class Slice:
    child: Plan
    n: int
    tail: bool


@dataclass(frozen=True, slots=True, eq=False)
class Unique:
    child: Plan
    subset: Names | None


@dataclass(frozen=True, slots=True, eq=False)
class DropNulls:
    child: Plan
    subset: Names | None


@dataclass(frozen=True, slots=True, eq=False)
class VStack:
    left: Plan
    right: Plan


def children(plan: Plan) -> tuple[Plan, ...]:
    """Return the input plans in evaluation order."""
    match plan:
        case Source():
            return ()
        case Join() | VStack():
            return plan.left, plan.right
        case _:
            return (plan.child,)


def execute(plan: Plan) -> DataFrame:
    """Evaluate inputs before their operation, left before right.

    Shared subplans are evaluated on each use. Recursion follows the depth of the plan.
    """
    match plan:
        case Source(frame):
            return frame
        case Select(child, exprs):
            return execute(child).select(*exprs)
        case WithColumns(child, exprs):
            return execute(child).with_columns(*exprs)
        case Filter(child, predicate):
            return execute(child).filter(predicate)
        case Sort(child, by, descending, nulls_last):
            return execute(child).sort(by, descending=descending, nulls_last=nulls_last)
        case GroupAggregate(child, keys, exprs):
            return execute(child).group_by(*keys).agg(*exprs)
        case Join(left, right, on, left_on, right_on, how, suffix):
            return execute(left).join(
                execute(right),
                on=on,
                left_on=left_on,
                right_on=right_on,
                how=how,
                suffix=suffix,
            )
        case Drop(child, names):
            return execute(child).drop(*names)
        case Rename(child, pairs):
            frame = execute(child)
            if any(not is_column_name(source) for source, _ in pairs):
                check_rename_names(frame, pairs)
            return frame.rename(dict(pairs))
        case Slice(child, n, tail):
            frame = execute(child)
            return frame.tail(n) if tail else frame.head(n)
        case Unique(child, subset):
            return execute(child).unique(subset)
        case DropNulls(child, subset):
            return execute(child).drop_nulls(subset)
        case VStack(left, right):
            return execute(left).vstack(execute(right))
