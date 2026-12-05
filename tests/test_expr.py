import operator
from collections.abc import Callable
from dataclasses import FrozenInstanceError
from math import inf, isnan, nan

import pytest
from helpers import number

from miniframe import (
    Boolean,
    CellValue,
    ComputeError,
    Expr,
    Float64,
    Int64,
    SchemaError,
    String,
    col,
    lit,
)
from miniframe.column import Column
from miniframe.dtype import INT64_MAX, INT64_MIN, DType
from miniframe.expr import (
    Scalar,
    _Aggregate,
    _Alias,
    _Binary,
    _Cast,
    _ColumnRef,
    _Fill,
    _Literal,
    _Unary,
    output_name,
    root_aggregation,
)


@pytest.mark.parametrize(
    ("value", "dtype"),
    [
        (INT64_MIN, Int64),
        (INT64_MAX, Int64),
        (False, Boolean),
        ("Київ", String),
        (None, None),
        (1.5, Float64),
        (nan, Float64),
        (-inf, Float64),
        (inf, Float64),
    ],
)
def test_literal(value: CellValue, dtype: DType | None) -> None:
    expr = lit(value)
    assert isinstance(expr, _Literal)
    assert expr.scalar.dtype is dtype
    if isinstance(value, float) and isnan(value):
        assert isnan(number(expr.scalar.value))
    else:
        assert expr.scalar.value == value


@pytest.mark.parametrize("value", [[], b"bytes", 1j, object()])
def test_reject_unsupported_scalars(value: object) -> None:
    message = f"^unsupported scalar type: {type(value).__name__}$"
    with pytest.raises(TypeError, match=message):
        lit(value)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=message):
        col("a").fill_null(value)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match=message):
        col("a") + value  # type: ignore[operator]


def test_expression_is_not_a_literal_replacement() -> None:
    with pytest.raises(TypeError, match="^unsupported scalar type: _ColumnRef$"):
        lit(col("x"))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="^unsupported scalar type: _ColumnRef$"):
        col("a").fill_null(col("x"))  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [INT64_MIN - 1, INT64_MAX + 1])
def test_validate_literal_bounds(value: int) -> None:
    with pytest.raises(ComputeError, match="^Int64 overflow$"):
        lit(value)


def test_col_builds_a_column_reference() -> None:
    assert isinstance(col(""), _ColumnRef)
    price = col("price")
    assert isinstance(price, _ColumnRef) and price.name == "price"


@pytest.mark.parametrize("name", [None, b"price", 42], ids=["none", "bytes", "int"])
def test_column_and_alias_names_must_be_strings(name: object) -> None:
    with pytest.raises(SchemaError, match="^column name must be a string$"):
        col(name)  # type: ignore[arg-type]
    with pytest.raises(SchemaError, match="^column name must be a string$"):
        col("price").alias(name)  # type: ignore[arg-type]


def test_cast_requires_a_dtype() -> None:
    with pytest.raises(SchemaError, match="^unsupported cast dtype: 'Float64'$"):
        col("price").cast("Float64")  # type: ignore[arg-type]


def test_output_name_requires_an_expression() -> None:
    with pytest.raises(TypeError, match=r"^expected an expression built with col\(\) or lit\(\)$"):
        output_name("price")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("operation", "kind"),
    [
        (operator.add, "add"),
        (operator.sub, "sub"),
        (operator.mul, "mul"),
        (operator.truediv, "div"),
        (operator.eq, "eq"),
        (operator.ne, "ne"),
        (operator.lt, "lt"),
        (operator.le, "le"),
        (operator.gt, "gt"),
        (operator.ge, "ge"),
        (operator.and_, "and"),
        (operator.or_, "or"),
    ],
)
def test_binary_nodes(operation: Callable, kind: str) -> None:
    left, right = col("left"), col("right")
    expr = operation(left, right)
    assert isinstance(expr, _Binary)
    assert expr.op == kind
    assert expr.left is left
    assert expr.right is right


@pytest.mark.parametrize(
    ("operation", "kind", "value"),
    [
        (operator.add, "add", 10),
        (operator.sub, "sub", 10),
        (operator.mul, "mul", 10),
        (operator.truediv, "div", 10),
        (operator.and_, "and", True),
        (operator.or_, "or", False),
    ],
)
def test_reflection_preserves_operand_order(
    operation: Callable, kind: str, value: CellValue
) -> None:
    source = col("x")
    expr = operation(value, source)
    assert isinstance(expr, _Binary)
    assert expr.op == kind
    assert isinstance(expr.left, _Literal)
    assert expr.left.scalar == Scalar(value)
    assert expr.right is source


def test_nested_lazy_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject_allocation(*args: object) -> None:
        pytest.fail("building an expression allocated a Column")

    monkeypatch.setattr(Column, "__init__", reject_allocation)
    source = col("absent")
    product = source * (lit(INT64_MAX) + 1)
    expr = (-product).cast(Float64).fill_null(0.0).alias("answer")
    assert isinstance(expr, _Alias)
    assert expr.name == "answer"
    assert isinstance(expr.operand, _Fill)
    assert expr.operand.replacement == Scalar(0.0, Float64)
    cast = expr.operand.operand
    assert isinstance(cast, _Cast)
    assert cast.dtype is Float64
    assert isinstance(cast.operand, _Unary)
    assert cast.operand.op == "neg"
    assert cast.operand.operand is product
    assert isinstance(product, _Binary) and product.left is source
    assert isinstance(product.right, _Binary) and product.right.op == "add"
    assert not hasattr(expr, "evaluate")


@pytest.mark.parametrize(
    ("build", "kind"),
    [(operator.invert, "not"), (Expr.is_null, "is_null"), (Expr.is_not_null, "is_not_null")],
)
def test_unary_nodes(build: Callable[[Expr], Expr], kind: str) -> None:
    source = col("flag")
    result = build(source)
    assert isinstance(result, _Unary)
    assert result.op == kind
    assert result.operand is source


@pytest.mark.parametrize(
    "op", ["sum", "mean", "min", "max", "count", "len", "n_unique", "std", "var", "first", "last"]
)
def test_reduction_metadata(op: str) -> None:
    source = col("v") + 1
    result = getattr(source, op)()
    assert isinstance(result, _Aggregate)
    assert result.op == op
    assert result.operand is source
    assert root_aggregation(result) is result
    assert root_aggregation(result.alias("x").alias("y")) is result
    assert root_aggregation(result + 1) is None
    assert root_aggregation(result.cast(Float64)) is None
    assert root_aggregation(source.alias("x")) is None


def test_expression_truth_value_is_ambiguous() -> None:
    expr = col("a") == col("a")
    assert isinstance(expr, Expr)
    with pytest.raises(TypeError, match="^the truth value of an Expr is ambiguous$"):
        bool(expr)
    with pytest.raises(TypeError, match="^the truth value of an Expr is ambiguous$"):
        _ = 0 < col("a") < 10


def test_expression_nodes_are_frozen_and_slotted() -> None:
    expr = col("a") == col("a")
    with pytest.raises(FrozenInstanceError):
        expr.left = lit(9)  # type: ignore[attr-defined]
    with pytest.raises(FrozenInstanceError):
        expr.left.name = "b"  # type: ignore[attr-defined]
    with pytest.raises(FrozenInstanceError):
        lit(1).scalar.value = 5  # type: ignore[attr-defined]
    assert not hasattr(expr, "__dict__")


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (lit(None), "literal"),
        (lit(2) + 3, "literal"),
        (lit(1).alias("one"), "one"),
        (lit(1) + (col("right") - col("left")), "right"),
        ((col("a").alias("inner") + col("b")).fill_null(0).sum(), "a"),
        (col("a").sum().alias("inner").alias("outer"), "outer"),
        ((lit(0) + col("")) * col("b"), ""),
        (lit(4).cast(Int64) + col("b"), "b"),
    ],
)
def test_output_names(expr: Expr, expected: str) -> None:
    assert output_name(expr) == expected
