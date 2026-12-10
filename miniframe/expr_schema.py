"""Structural types of grouped operands, independent of a partition and its values."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .dtype import Boolean, Categorical, DType, String
from .errors import ColumnNotFoundError, ComputeError, SchemaError, ShapeError
from .expr import (
    Aggregate,
    Alias,
    Binary,
    BinaryOp,
    Cast,
    ColumnRef,
    Cumulative,
    Expr,
    Fill,
    LiteralExpr,
    Over,
    Rank,
    Rolling,
    Shift,
    Unary,
)
from .kernels import arithmetic, compare, logic
from .kernels.aggregate import reduction_spec
from .kernels.cast import can_cast
from .ops.window import rank_dtype


@dataclass(frozen=True, slots=True)
class OperandType:
    """Logical type and representation visible before computing an operand."""

    dtype: DType | None
    scalar: bool
    known_null: bool = False
    literal_bool: bool | None = None

    def broadcast_dtype(self) -> DType:
        if self.dtype is None:
            raise SchemaError("an untyped null needs a dtype to broadcast")
        return self.dtype


def _binary_type(op: BinaryOp, left: OperandType, right: OperandType) -> OperandType:
    scalar = left.scalar and right.scalar
    a, b = left.dtype, right.dtype
    if op in ("and", "or"):
        logic.require_boolean_dtype(a or Boolean)
        logic.require_boolean_dtype(b or Boolean)
        neutral = op == "and"
        null = (
            (left.known_null and right.known_null)
            or (left.known_null and right.literal_bool is neutral)
            or (right.known_null and left.literal_bool is neutral)
        )
        return OperandType(Boolean, scalar, null)

    def kernel_dtype(value: OperandType, materialized: bool) -> DType | None:
        dtype = value.dtype
        raw_scalar = value.scalar and not materialized and not value.known_null
        if op in ("add", "sub", "mul", "div") and dtype is not None:
            arithmetic.require_numeric_dtype(dtype, raw_scalar=raw_scalar)
        return String if raw_scalar and dtype is Categorical else dtype

    left_dtype = kernel_dtype(left, scalar and a is not None)
    right_dtype = kernel_dtype(right, scalar and a is None)
    null = left.known_null or right.known_null
    if op in ("add", "sub", "mul", "div"):
        if a is None and b is None:
            raise SchemaError("arithmetic on two untyped nulls requires a numeric dtype")
        return OperandType(arithmetic.result_dtype(a, b, divide=op == "div"), scalar, null)
    if left_dtype is not None and right_dtype is not None:
        compare.check_comparable(left_dtype, right_dtype)
    return OperandType(Boolean, scalar, null)


def grouped_operand_types(
    expressions: Iterable[Expr], schema: Mapping[str, DType]
) -> list[OperandType]:
    """Check operands left to right. A forbidden cast has no usable type for its parent."""
    forbidden: tuple[DType, DType] | None = None

    def visit(expr: Expr) -> OperandType | None:
        nonlocal forbidden
        match expr:
            case ColumnRef(name):
                if name not in schema:
                    raise ColumnNotFoundError(f"column not found: {name!r}")
                return OperandType(schema[name], False)
            case LiteralExpr(scalar):
                boolean = scalar.value if type(scalar.value) is bool and expr.value_known else None
                return OperandType(
                    scalar.dtype, True, scalar.value is None and expr.value_known, boolean
                )
            case Alias(child, _):
                return visit(child)
            case Binary(op, left, right):
                a, b = visit(left), visit(right)
                return None if a is None or b is None else _binary_type(op, a, b)
            case Over():
                raise ShapeError("over cannot be nested inside a grouped aggregate")
            case (
                Unary()
                | Cast()
                | Fill()
                | Aggregate()
                | Cumulative()
                | Rolling()
                | Rank()
                | Shift()
            ):
                value = visit(expr.operand)
                if value is None:
                    return None
            case _:
                raise TypeError("expected an expression built with col() or lit()")

        match expr:
            case Cast(_, target):
                if value.dtype is not None and not can_cast(value.dtype, target):
                    if forbidden is None:
                        forbidden = value.dtype, target
                    return None
                return OperandType(target, value.scalar, value.known_null)
            case Fill(_, replacement):
                dtype = value.dtype or replacement.dtype
                if dtype is not None and not dtype.accepts(replacement.value):
                    raise SchemaError(
                        f"{dtype.value} cannot store {type(replacement.value).__name__} at position 0"
                    )
                return OperandType(
                    dtype, value.scalar, value.known_null and replacement.value is None
                )
            case Unary("is_null" | "is_not_null", _):
                return OperandType(Boolean, value.scalar)
            case Unary("not", _):
                logic.require_boolean_dtype(value.dtype or Boolean)
                return OperandType(Boolean, value.scalar, value.known_null)
            case Unary("neg", _):
                arithmetic.require_numeric_dtype(value.broadcast_dtype())
                return value
            case Rank(_, method, _):
                value.broadcast_dtype()
                return OperandType(rank_dtype(method), False)
            case Shift():
                return OperandType(value.broadcast_dtype(), False)
            case Aggregate(reduction) | Cumulative(reduction) | Rolling(reduction):
                source = value.broadcast_dtype()
                dtype = reduction_spec(reduction, source).output_dtype(source)
                return OperandType(dtype, isinstance(expr, Aggregate))
        raise TypeError("expected an expression built with col() or lit()")

    types = [result for expr in expressions if (result := visit(expr)) is not None]
    if forbidden is not None:
        source, target = forbidden
        raise ComputeError(f"cannot cast {source.value} to {target.value}")
    return types
