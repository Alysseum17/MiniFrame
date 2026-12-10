"""Immutable expression syntax, structural traversal, and output metadata."""

from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Literal

from .dtype import CellValue, DType, Int64, scalar_dtype
from .errors import ComputeError, SchemaError, ShapeError
from .kernels.aggregate import AggregateOp
from .ops import window

type _Arithmetic = Literal["add", "sub", "mul", "div"]
type _Comparison = Literal["eq", "ne", "lt", "le", "gt", "ge"]
type BinaryOp = _Arithmetic | _Comparison | Literal["and", "or"]
type _UnaryOp = Literal["neg", "not", "is_null", "is_not_null"]
type _Operand = Expr | CellValue


@dataclass(frozen=True, slots=True)
class Scalar:
    """Internal evaluation value. Only a bare null may lack a dtype."""

    value: CellValue
    dtype: DType | None = None

    def __post_init__(self) -> None:
        dtype = self.dtype
        if dtype is None:
            if self.value is None:
                return
            dtype = scalar_dtype(self.value)
            if dtype is None:
                raise TypeError(f"unsupported scalar type: {type(self.value).__name__}")
            object.__setattr__(self, "dtype", dtype)
        if not isinstance(dtype, DType):
            raise SchemaError(f"unsupported scalar dtype: {dtype!r}")
        if not dtype.accepts(self.value):
            if dtype is Int64 and type(self.value) is int:
                raise ComputeError("Int64 overflow")
            raise SchemaError(f"{dtype.value} cannot store {type(self.value).__name__}")


class Expr:
    """A deferred computation built with col(), lit(), and expression operators."""

    __slots__ = ()

    def __bool__(self) -> bool:
        raise TypeError("the truth value of an Expr is ambiguous")

    def __add__(self, other: _Operand) -> Expr:
        return Binary("add", self, _as_expr(other))

    def __radd__(self, other: CellValue) -> Expr:
        return Binary("add", lit(other), self)

    def __sub__(self, other: _Operand) -> Expr:
        return Binary("sub", self, _as_expr(other))

    def __rsub__(self, other: CellValue) -> Expr:
        return Binary("sub", lit(other), self)

    def __mul__(self, other: _Operand) -> Expr:
        return Binary("mul", self, _as_expr(other))

    def __rmul__(self, other: CellValue) -> Expr:
        return Binary("mul", lit(other), self)

    def __truediv__(self, other: _Operand) -> Expr:
        return Binary("div", self, _as_expr(other))

    def __rtruediv__(self, other: CellValue) -> Expr:
        return Binary("div", lit(other), self)

    def __neg__(self) -> Expr:
        return Unary("neg", self)

    def __eq__(self, other: _Operand) -> Expr:  # type: ignore[override]
        return Binary("eq", self, _as_expr(other))

    def __ne__(self, other: _Operand) -> Expr:  # type: ignore[override]
        return Binary("ne", self, _as_expr(other))

    def __lt__(self, other: _Operand) -> Expr:
        return Binary("lt", self, _as_expr(other))

    def __le__(self, other: _Operand) -> Expr:
        return Binary("le", self, _as_expr(other))

    def __gt__(self, other: _Operand) -> Expr:
        return Binary("gt", self, _as_expr(other))

    def __ge__(self, other: _Operand) -> Expr:
        return Binary("ge", self, _as_expr(other))

    def __and__(self, other: _Operand) -> Expr:
        return Binary("and", self, _as_expr(other))

    def __rand__(self, other: CellValue) -> Expr:
        return Binary("and", lit(other), self)

    def __or__(self, other: _Operand) -> Expr:
        return Binary("or", self, _as_expr(other))

    def __ror__(self, other: CellValue) -> Expr:
        return Binary("or", lit(other), self)

    def __invert__(self) -> Expr:
        return Unary("not", self)

    def is_null(self) -> Expr:
        """Mark null positions with True in a fully valid Boolean result."""
        return Unary("is_null", self)

    def is_not_null(self) -> Expr:
        """Mark valid positions with True in a fully valid Boolean result."""
        return Unary("is_not_null", self)

    def fill_null(self, value: CellValue) -> Expr:
        """Replace nulls with a compatible scalar. None leaves the operand unchanged."""
        return Fill(self, Scalar(value))

    def cast(self, dtype: DType) -> Expr:
        """Request a strict cast. Casting a bare null gives it a dtype."""
        if not isinstance(dtype, DType):
            raise SchemaError(f"unsupported cast dtype: {dtype!r}")
        return Cast(self, dtype)

    def alias(self, name: str) -> Expr:
        """Name this expression's output in its execution context."""
        return Alias(self, check_name(name))

    def sum(self) -> Expr:
        """Sum valid numeric values, checking only the final exact Int64 total for overflow."""
        return Aggregate("sum", self)

    def mean(self) -> Expr:
        """Average valid numeric values, returning null for an empty sample."""
        return Aggregate("mean", self)

    def min(self) -> Expr:
        """Select the least valid value, preserving the first tie."""
        return Aggregate("min", self)

    def max(self) -> Expr:
        """Select the greatest valid value, preserving the first tie."""
        return Aggregate("max", self)

    def count(self) -> Expr:
        """Count valid positions."""
        return Aggregate("count", self)

    def len(self) -> Expr:
        """Count all positions, including nulls."""
        return Aggregate("len", self)

    def n_unique(self) -> Expr:
        """Count distinct values, counting null and NaN once each when present."""
        return Aggregate("n_unique", self)

    def std(self) -> Expr:
        """Compute sample standard deviation with at least two valid observations."""
        return Aggregate("std", self)

    def var(self) -> Expr:
        """Compute sample variance with at least two valid observations."""
        return Aggregate("var", self)

    def first(self) -> Expr:
        """Read the first position, including null, or return null for empty input."""
        return Aggregate("first", self)

    def last(self) -> Expr:
        """Read the last position, including null, or return null for empty input."""
        return Aggregate("last", self)

    def rolling_sum(self, window_size: int, min_periods: int | None = None) -> Expr:
        """Sum valid trailing values. The default minimum is the window size.

        Check Int64 overflow only for emitted totals.
        """
        return Rolling(
            "sum", self, window_size, window.resolve_min_periods(window_size, min_periods)
        )

    def rolling_mean(self, window_size: int, min_periods: int | None = None) -> Expr:
        """Average valid trailing values as Float64, with the minimum rule of rolling_sum."""
        return Rolling(
            "mean", self, window_size, window.resolve_min_periods(window_size, min_periods)
        )

    def rolling_min(self, window_size: int, min_periods: int | None = None) -> Expr:
        """Take the smallest valid trailing value under the ordering of the min aggregate."""
        return Rolling(
            "min", self, window_size, window.resolve_min_periods(window_size, min_periods)
        )

    def rolling_max(self, window_size: int, min_periods: int | None = None) -> Expr:
        """Take the largest valid trailing value under the ordering of the max aggregate."""
        return Rolling(
            "max", self, window_size, window.resolve_min_periods(window_size, min_periods)
        )

    def cum_sum(self) -> Expr:
        """Sum each non-null prefix and check Int64 overflow at each emitted result."""
        return Cumulative("sum", self)

    def cum_min(self) -> Expr:
        """Emit the smallest valid value so far at each non-null row. Null rows stay null."""
        return Cumulative("min", self)

    def cum_max(self) -> Expr:
        """Emit the largest valid value so far at each non-null row. Null rows stay null."""
        return Cumulative("max", self)

    def rank(self, method: window.RankMethod = "average", descending: bool = False) -> Expr:
        """Rank valid rows from one. Average returns Float64, other methods Int64.

        Null rows stay null. Ordinal ties follow original row order.
        """
        window.validate_rank(method, descending)
        return Rank(self, method, descending)

    def shift(self, n: int) -> Expr:
        """Move values later for positive n and earlier for negative n, filling gaps with null."""
        window.validate_shift(n)
        return Shift(self, n)

    def over(self, *keys: str | Expr) -> Expr:
        """Evaluate a root aggregation or window independently within each partition.

        Aggregates broadcast their result. Cumulative, rolling, rank and shift operations
        return one value per row in input order. Nested over is disallowed, and keys
        cannot contain an aggregation or over.
        """
        root = without_aliases(self)
        if not isinstance(root, (Aggregate, Cumulative, Rolling, Rank, Shift)):
            raise ShapeError("over requires a root aggregation or window operation")
        if not keys:
            raise ValueError("over requires at least one grouping key")
        if any(not isinstance(key, (str, Expr)) for key in keys):
            raise TypeError("grouping keys must be strings or expressions")
        grouped = Over(root, tuple(col(key) if isinstance(key, str) else key for key in keys))
        return grouped.alias(self.name) if isinstance(self, Alias) else grouped


@dataclass(frozen=True, slots=True, eq=False)
class ColumnRef(Expr):
    name: str


@dataclass(frozen=True, slots=True, eq=False)
class LiteralExpr(Expr):
    """A scalar with its pre-fold null/Boolean evidence for grouped type diagnostics."""

    scalar: Scalar
    value_known: bool = True


@dataclass(frozen=True, slots=True, eq=False)
class Binary(Expr):
    op: BinaryOp
    left: Expr
    right: Expr


@dataclass(frozen=True, slots=True, eq=False)
class Unary(Expr):
    op: _UnaryOp
    operand: Expr


@dataclass(frozen=True, slots=True, eq=False)
class Fill(Expr):
    operand: Expr
    replacement: Scalar


@dataclass(frozen=True, slots=True, eq=False)
class Cast(Expr):
    operand: Expr
    dtype: DType


@dataclass(frozen=True, slots=True, eq=False)
class Alias(Expr):
    operand: Expr
    name: str


@dataclass(frozen=True, slots=True, eq=False)
class Aggregate(Expr):
    op: AggregateOp
    operand: Expr


@dataclass(frozen=True, slots=True, eq=False)
class Rolling(Expr):
    op: window.RollingOp
    operand: Expr
    window_size: int
    min_periods: int


@dataclass(frozen=True, slots=True, eq=False)
class Cumulative(Expr):
    op: window.CumulativeOp
    operand: Expr


@dataclass(frozen=True, slots=True, eq=False)
class Rank(Expr):
    operand: Expr
    method: window.RankMethod
    descending: bool


@dataclass(frozen=True, slots=True, eq=False)
class Shift(Expr):
    operand: Expr
    n: int


type Window = Cumulative | Rolling | Rank | Shift


@dataclass(frozen=True, slots=True, eq=False)
class Over(Expr):
    operand: Aggregate | Window
    keys: tuple[Expr, ...]


_ROW_LOCAL = (ColumnRef, LiteralExpr, Alias, Binary, Unary, Fill, Cast)


def is_column_name(name: object) -> bool:
    """Check the name type without invoking user-defined methods."""
    return type(name) is str


def check_name(name: str) -> str:
    if not is_column_name(name):
        raise SchemaError("column name must be a string")
    return name


def col(name: str) -> Expr:
    """Reference a named column in a future execution context."""
    return ColumnRef(check_name(name))


def lit(value: CellValue) -> Expr:
    """Describe a built-in scalar. Use lit(None).cast(dtype) to materialize a null column."""
    return LiteralExpr(Scalar(value))


def _as_expr(value: _Operand) -> Expr:
    return value if isinstance(value, Expr) else lit(value)


def child_expressions(expr: Expr) -> tuple[Expr, ...]:
    match expr:
        case ColumnRef() | LiteralExpr():
            return ()
        case Binary(_, left, right):
            return left, right
        case (
            Unary()
            | Fill()
            | Cast()
            | Alias()
            | Aggregate()
            | Rolling()
            | Cumulative()
            | Rank()
            | Shift()
        ):
            return (expr.operand,)
        case Over(operand, keys):
            return operand, *keys
        case _:
            raise TypeError("expected an expression built with col() or lit()")


def with_children(expr: Expr, children: tuple[Expr, ...]) -> Expr:
    """Rebuild a node around new operands given in child_expressions order, reusing it if unchanged."""
    if all(new is old for new, old in zip(children, child_expressions(expr), strict=True)):
        return expr
    match expr:
        case Binary(op):
            return Binary(op, *children)
        case Over():
            operand, *keys = children
            if not isinstance(operand, Aggregate | Cumulative | Rolling | Rank | Shift):
                raise ShapeError("over requires a root aggregation or window operation")
            return Over(operand, tuple(keys))
        case (
            Unary()
            | Fill()
            | Cast()
            | Alias()
            | Aggregate()
            | Rolling()
            | Cumulative()
            | Rank()
            | Shift()
        ):
            return replace(expr, operand=children[0])
        case _:
            raise TypeError("expected an expression with operands")


def walk(expr: Expr) -> Iterator[Expr]:
    """Yield the tree in preorder, following operands from left to right."""
    pending = [expr]
    while pending:
        node = pending.pop()
        yield node
        pending.extend(reversed(child_expressions(node)))


def output_name(expr: Expr) -> str:
    """Use the outer alias, first source name in operand order, or 'literal'."""
    if isinstance(expr, Alias):
        return expr.name
    return next((node.name for node in walk(expr) if isinstance(node, ColumnRef)), "literal")


def without_aliases(expr: Expr) -> Expr:
    while isinstance(expr, Alias):
        expr = expr.operand
    return expr


def root_aggregation(expr: Expr) -> Aggregate | None:
    """Return the reduction an expression ends in, looking through surrounding aliases."""
    expr = without_aliases(expr)
    return expr if isinstance(expr, Aggregate) else None


def is_row_local(expr: Expr) -> bool:
    """Whether every output row depends only on the same input row.

    Only node kinds known to be row-local qualify, so an unfamiliar node never does.
    """
    return all(isinstance(node, _ROW_LOCAL) for node in walk(expr))


def contains_over(expr: Expr) -> bool:
    return any(isinstance(node, Over) for node in walk(expr))


def contains_group_context(expr: Expr) -> bool:
    return any(isinstance(node, (Aggregate, Over)) for node in walk(expr))


def referenced_columns(expr: Expr) -> set[str]:
    return {node.name for node in walk(expr) if isinstance(node, ColumnRef)}
