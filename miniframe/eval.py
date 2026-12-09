"""Internal expression execution over a mapping of equal-height columns."""

from array import array
from collections.abc import Mapping, Sequence
from itertools import repeat
from typing import cast

from .bitmap import Bitmap
from .column import Column
from .dtype import Boolean, CellValue, DType
from .errors import ColumnNotFoundError, SchemaError, ShapeError
from .expr import (
    AggregateOp,
    Expr,
    Scalar,
    _Aggregate,
    _Alias,
    _Binary,
    _BinaryOp,
    _Cast,
    _ColumnRef,
    _Cumulative,
    _Fill,
    _Literal,
    _Over,
    _Rank,
    _Rolling,
    _Shift,
    _Unary,
    _Window,
    check_name,
    contains_group_context,
    contains_over,
    is_row_local,
    referenced_columns,
)
from .expr_schema import grouped_operand_types
from .kernels import aggregate, arithmetic, compare, logic
from .kernels.cast import cast_column
from .ops import window
from .ops.groupby import Partition, reduce_groups

type Value = Column | Scalar

_ARITHMETIC = {
    "add": arithmetic.add,
    "sub": arithmetic.subtract,
    "mul": arithmetic.multiply,
    "div": arithmetic.divide,
}
_COMPARISON = {
    "eq": compare.eq,
    "ne": compare.ne,
    "lt": compare.lt,
    "le": compare.le,
    "gt": compare.gt,
    "ge": compare.ge,
}


def _check_height(height: int) -> None:
    if type(height) is not int:
        raise TypeError("height must be an int")
    if height < 0:
        raise ShapeError("height must be nonnegative")


def broadcast_scalar(scalar: Scalar, *, height: int) -> Column:
    """Repeat a typed scalar to the requested height, including zero."""
    _check_height(height)
    if scalar.dtype is None:
        raise SchemaError("an untyped null needs a dtype to broadcast")
    unit = Column((scalar.value,), scalar.dtype)
    if height == 1:
        return unit
    values = unit.storage
    if isinstance(values, Bitmap):
        values = Bitmap(height, scalar.value is True)
    elif isinstance(values, array):
        values = values * height
    else:
        return unit.take(repeat(0, height))
    return unit.with_storage(values, Bitmap(height, scalar.value is not None))


def _as_column(value: Value, height: int, null_dtype: DType | None = None) -> Column:
    if isinstance(value, Column):
        return value
    if value.dtype is None:
        value = Scalar(None, null_dtype)
    return broadcast_scalar(value, height=height)


def _scalar_at_zero(column: Column) -> Scalar:
    return Scalar(column.get(0), column.dtype)


def _kernel_operand(value: Value, height: int) -> Column | CellValue:
    if isinstance(value, Column):
        return value
    if value.value is None and value.dtype is not None:
        return broadcast_scalar(value, height=height)
    return value.value


def _binary(op: _BinaryOp, left: Value, right: Value, height: int) -> Value:
    scalar_result = isinstance(left, Scalar) and isinstance(right, Scalar)
    length = 1 if scalar_result else height
    if op in ("and", "or"):
        kernel = logic.and_kleene if op == "and" else logic.or_kleene
        result = kernel(_as_column(left, length, Boolean), _as_column(right, length, Boolean))
    else:
        if scalar_result:
            if left.dtype is not None:
                left = _as_column(left, 1)
            elif right.dtype is not None:
                right = _as_column(right, 1)
            elif op in _COMPARISON:
                return Scalar(None, Boolean)
            else:
                raise SchemaError("arithmetic on two untyped nulls requires a numeric dtype")
        a, b = _kernel_operand(left, length), _kernel_operand(right, length)
        if op in _ARITHMETIC:
            result = _ARITHMETIC[op](a, b)
        else:
            result = _COMPARISON[op](a, b)
    return _scalar_at_zero(result) if scalar_result else result


def _elementwise(expr: _Unary | _Fill | _Cast, value: Value) -> Value:
    if isinstance(expr, _Cast):
        if value.dtype is None:
            return Scalar(None, expr.dtype)
        result = cast_column(_as_column(value, 1), expr.dtype)
    elif isinstance(expr, _Fill):
        if value.dtype is None:
            return expr.replacement
        result = _as_column(value, 1).fill_null(expr.replacement.value)
    elif expr.op in ("is_null", "is_not_null"):
        is_null = expr.op == "is_null"
        if isinstance(value, Scalar):
            return Scalar((value.value is None) == is_null, Boolean)
        return value._null_mask(is_null=is_null)
    elif expr.op == "neg":
        result = arithmetic.negate(_as_column(value, 1))
    else:
        result = logic.not_kleene(_as_column(value, 1, Boolean))
    return _scalar_at_zero(result) if isinstance(value, Scalar) else result


def _reduce(op: AggregateOp, value: Value, height: int) -> Scalar:
    column = _as_column(value, height)
    spec = aggregate.reduction_spec(op, column.dtype)
    return Scalar(spec.reduce(column), spec.output_dtype(column.dtype))


def evaluate_expr(expr: Expr, columns: Mapping[str, Column], *, height: int) -> Value:
    """Evaluate in left-to-right dependency order. Scalar reduction inputs span the context."""
    _check_height(height)
    if not isinstance(columns, Mapping):
        raise TypeError("expected a mapping of names to Columns")
    for name, column in columns.items():
        check_name(name)
        if not isinstance(column, Column):
            raise TypeError(f"expected a Column for {name!r}")
        if len(column) != height:
            raise ShapeError(f"column {name!r} has length {len(column)}, expected {height}")

    def visit(node: Expr) -> Value:
        match node:
            case _ColumnRef(name):
                if name not in columns:
                    raise ColumnNotFoundError(f"column not found: {name!r}")
                return columns[name]
            case _Literal(scalar):
                return scalar
            case _Alias(operand, _):
                return visit(operand)
            case _Binary(op, left, right):
                return _binary(op, visit(left), visit(right), height)
            case _Rolling(op, operand, window_size, min_periods):
                return window.rolling(
                    _as_column(visit(operand), height), op, window_size, min_periods
                )
            case _Cumulative(op, operand):
                return window.cumulative(_as_column(visit(operand), height), op)
            case _Rank(operand, method, descending):
                return window.rank(_as_column(visit(operand), height), method, descending)
            case _Shift(operand, n):
                return window.shift(_as_column(visit(operand), height), n)
            case _Over(operand, keys):
                if any(map(contains_group_context, keys)):
                    raise ShapeError("over keys cannot contain an aggregation or over")
                partition = Partition.from_keys(
                    tuple(_as_column(visit(key), height) for key in keys), height
                )
                if isinstance(operand, _Aggregate):
                    [reduced] = evaluate_grouped(
                        {"over": operand}, columns, partition, validate_schema=False
                    ).values()
                    return partition.broadcast(reduced)
                return _window_within_groups(operand, columns, partition)
            case _Aggregate(op, operand):
                return _reduce(op, visit(operand), height)
            case _Unary() | _Fill() | _Cast():
                return _elementwise(node, visit(node.operand))
            case _:
                raise TypeError("expected an expression built with col() or lit()")

    return visit(expr)


def _gather_group(columns: Mapping[str, Column], rows: Sequence[int]) -> dict[str, Column]:
    return {name: column.take(rows) for name, column in columns.items()}


def _window_within_groups(
    expr: _Window, columns: Mapping[str, Column], partition: Partition
) -> Column:
    if contains_over(expr):
        raise ShapeError("over cannot be nested inside a partitioned window")
    source = {name: columns[name] for name in referenced_columns(expr) if name in columns}

    def evaluate(rows: Sequence[int]) -> Column:
        result = evaluate_expr(expr, _gather_group(source, rows), height=len(rows))
        if not isinstance(result, Column) or len(result) != len(rows):
            raise ShapeError("partitioned window must return one value per group row")
        return result

    if not partition.groups:
        return evaluate(())
    return partition.scatter(evaluate(rows) for rows in partition.groups)


def _reduce_within_groups(
    reductions: Mapping[str, _Aggregate], columns: Mapping[str, Column], partition: Partition
) -> dict[str, Column]:
    """Evaluate whole aggregate expressions on the gathered rows of each group."""
    if not reductions:
        return {}
    names = set().union(*map(referenced_columns, reductions.values()))
    source = {name: column for name, column in columns.items() if name in names}

    def reduce(rows: Sequence[int]) -> list[Scalar]:
        group = _gather_group(source, rows)
        return [
            cast(Scalar, evaluate_expr(reduction, group, height=len(rows)))
            for reduction in reductions.values()
        ]

    results = [reduce(rows) for rows in partition.groups]
    schema = results[0] if results else reduce(())
    return {
        name: Column((scalars[i].value for scalars in results), cast(DType, schema[i].dtype))
        for i, name in enumerate(reductions)
    }


def evaluate_grouped(
    reductions: Mapping[str, _Aggregate],
    columns: Mapping[str, Column],
    partition: Partition,
    *,
    validate_schema: bool = True,
) -> dict[str, Column]:
    """Reduce every expression within each group, with one output row per group.

    A row-local operand has the same value in any context, so it is evaluated once over
    the whole frame and fed to the group accumulators. Any other operand depends on its
    neighbours, so the aggregate is evaluated on the rows of one group at a time. With no
    groups it is evaluated once on zero rows to validate it and determine its dtype.
    """
    if any(contains_over(reduction) for reduction in reductions.values()):
        raise ShapeError("over cannot be nested inside a grouped aggregate")
    if validate_schema:
        grouped_operand_types(
            reductions.values(), {name: column.dtype for name, column in columns.items()}
        )
    local: dict[str, tuple[AggregateOp, Column]] = {}
    contextual: dict[str, _Aggregate] = {}
    for name, reduction in reductions.items():
        if is_row_local(reduction.operand):
            operand = evaluate_expr(reduction.operand, columns, height=partition.height)
            local[name] = reduction.op, _as_column(operand, partition.height)
        else:
            contextual[name] = reduction
    results = reduce_groups(local, partition) | _reduce_within_groups(
        contextual, columns, partition
    )
    return {name: results[name] for name in reductions}
