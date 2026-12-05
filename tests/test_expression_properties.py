import operator
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from itertools import product, repeat
from math import copysign, inf, isfinite, nan
from typing import cast

import pytest
from helpers import assert_fails, assert_frame_consistent, column_of
from hypothesis import given
from hypothesis import strategies as st
from strategies import (
    Row,
    expression_height,
    expression_value,
    frame_snapshot,
    logical_value,
)

import miniframe as mf
from miniframe import Boolean, Categorical, CellValue, DType, Expr, Float64, Int64, String, col, lit
from miniframe.column import Column
from miniframe.eval import Scalar, evaluate_expr


class ReferenceError(ValueError):
    pass


NUMERIC = (Int64, Float64)
ARITHMETIC = {
    "add": operator.add,
    "sub": operator.sub,
    "mul": operator.mul,
    "div": operator.truediv,
}
COMPARISONS = {
    "eq": operator.eq,
    "ne": operator.ne,
    "lt": operator.lt,
    "le": operator.le,
    "gt": operator.gt,
    "ge": operator.ge,
}
KLEENE: dict[str, dict[tuple[CellValue, CellValue], bool | None]] = {
    "and": {
        (True, True): True,
        (True, None): None,
        (None, True): None,
        (None, None): None,
    },
    "or": {
        (False, False): False,
        (False, None): None,
        (None, False): None,
        (None, None): None,
    },
}
CAST_SOURCES = {
    Int64: (Int64, Float64, Boolean, String, None),
    Float64: (Float64, Int64, String, None),
    Boolean: (Boolean, None),
    String: (String, Categorical, None),
    Categorical: (Categorical, String, None),
}


def checked(value: int) -> int:
    if not -(2**63) <= value < 2**63:
        raise ReferenceError("Int64 range")
    return value


def decimal_text(value: str, *, integer: bool) -> int | float:
    if integer:
        digits = value[1:] if value.startswith(("+", "-")) else value
        if not digits.isascii() or not digits.isdecimal():
            raise ReferenceError("decimal integer")
        return checked(int(value))

    if set(value) - set("0123456789+-.eE"):
        raise ReferenceError("decimal float")
    try:
        result = float(value)
    except ValueError as error:
        raise ReferenceError("decimal float") from error
    mantissa = value.lower().split("e", 1)[0]
    if not isfinite(result) or (result == 0.0 and any(digit in mantissa for digit in "123456789")):
        raise ReferenceError("Float64 range")
    return result


def convert(value: CellValue, target: DType) -> CellValue:
    if value is None or target in (String, Categorical, Boolean):
        return value
    if isinstance(value, str):
        return decimal_text(value, integer=target is Int64)
    if target is Int64:
        if isinstance(value, float) and (not isfinite(value) or value % 1 != 0):
            raise ReferenceError("finite integer")
        return checked(int(value))
    result = float(value)
    if result != value and isinstance(value, int):
        raise ReferenceError("Float64 precision")
    return result


def arithmetic(op: str, left: int | float, right: int | float, dtype: DType) -> int | float:
    if op == "div":
        try:
            return float(left) / float(right)
        except ZeroDivisionError:
            if left == 0 or left != left:
                return nan
            return inf if copysign(1, left) == copysign(1, right) else -inf
    result = ARITHMETIC[op](left, right)
    return checked(result) if dtype is Int64 else float(result)


@dataclass(frozen=True)
class Signature:
    operation: str
    output: DType
    inputs: tuple[DType | None, ...]


def signatures() -> list[Signature]:
    numeric_pairs = [(a, b) for a, b in product((*NUMERIC, None), repeat=2) if a or b]
    comparable_pairs = [
        *numeric_pairs,
        *product((String, Categorical, None), repeat=2),
        (Boolean, Boolean),
        (Boolean, None),
        (None, Boolean),
    ]
    return [
        *(
            Signature(op, Float64 if op == "div" or Float64 in pair else Int64, pair)
            for op in ARITHMETIC
            for pair in numeric_pairs
        ),
        *(Signature("neg", dtype, (dtype,)) for dtype in NUMERIC),
        *(Signature(op, Boolean, pair) for op in COMPARISONS for pair in comparable_pairs),
        *(
            Signature(op, Boolean, pair)
            for op in KLEENE
            for pair in product((Boolean, None), repeat=2)
        ),
        *(Signature("not", Boolean, (dtype,)) for dtype in (Boolean, None)),
        *(
            Signature(op, Boolean, (dtype,))
            for op in ("is_null", "is_not_null")
            for dtype in (*DType, None)
        ),
        *(Signature("fill", dtype, (dtype,)) for dtype in DType),
        *(Signature("fill", dtype, (None,)) for dtype in DType if dtype is not Categorical),
        *(
            Signature("cast", target, (source,))
            for target, sources in CAST_SOURCES.items()
            for source in sources
        ),
    ]


SIGNATURES = signatures()
ROOTS = tuple(dict.fromkeys(signature.operation for signature in SIGNATURES))


@dataclass(frozen=True, eq=False)
class RowTree:
    expr: Expr
    columnar: bool
    read: Callable[[Sequence[Row]], list[CellValue]]


def column(name: str) -> RowTree:
    return RowTree(col(name), True, lambda rows: [row[name] for row in rows])


def literal(value: CellValue, dtype: DType | None) -> RowTree:
    expr = lit(value)
    if dtype is not None and (value is None or dtype is Categorical):
        expr = expr.cast(dtype)
    return RowTree(expr, False, lambda _: [value])


def apply_signature(
    signature: Signature, children: list[RowTree], replacement: CellValue = None
) -> RowTree:
    op, dtype = signature.operation, signature.output
    a, *others = [child.expr for child in children]
    binary = ARITHMETIC | COMPARISONS | {"and": operator.and_, "or": operator.or_}
    if op in binary:
        expr = binary[op](a, others[0])
    elif op == "fill":
        expr = a.fill_null(replacement)
    elif op == "cast":
        expr = a.cast(dtype)
    else:
        expr = {
            "neg": Expr.__neg__,
            "not": Expr.__invert__,
            "is_null": Expr.is_null,
            "is_not_null": Expr.is_not_null,
        }[op](a)

    def model(x: CellValue, *rest: CellValue) -> CellValue:
        if op in KLEENE:
            return KLEENE[op].get((x, rest[0]), op == "or")
        if op == "is_null":
            return x is None
        if op == "is_not_null":
            return x is not None
        if op == "fill":
            return replacement if x is None else x
        if op == "cast":
            return convert(x, dtype)
        if op == "not":
            return {True: False, False: True, None: None}[cast(bool | None, x)]
        if x is None:
            return None
        if op == "neg":
            return checked(-cast(int, x)) if dtype is Int64 else -cast(float, x)
        y = rest[0]
        if y is None:
            return None
        if op in COMPARISONS:
            return COMPARISONS[op](x, y)
        return arithmetic(op, cast(int | float, x), cast(int | float, y), dtype)

    columnar = any(child.columnar for child in children)

    def read(rows: Sequence[Row]) -> list[CellValue]:
        inputs = [child.read(rows) for child in children]
        length = len(rows) if columnar else 1
        aligned = [
            cells if child.columnar else repeat(cells[0], length)
            for cells, child in zip(inputs, children, strict=True)
        ]
        result = []
        for position, cells in enumerate(zip(*aligned, strict=True)):
            try:
                result.append(model(*cells))
            except ReferenceError as failure:
                if op != "cast":
                    raise ReferenceError("Int64 overflow") from failure
                source = signature.inputs[0]
                assert source is not None
                reason = {
                    "Int64 range": "outside Int64 range",
                    "Float64 range": "outside Float64 range",
                    "decimal integer": "expected a decimal integer",
                    "decimal float": "expected a decimal number",
                    "finite integer": "expected a finite integral value",
                    "Float64 precision": "integer loses precision in Float64",
                }[str(failure)]
                raise ReferenceError(
                    f"{source.value} to {dtype.value} at position {position}: {reason}"
                ) from failure
        return result

    return RowTree(expr, columnar, read)


@st.composite
def row_trees(
    draw: st.DrawFn,
    schema: dict[str, DType],
    dtype: DType | None,
    depth: int,
    *,
    signature: Signature | None = None,
    nested: bool = False,
) -> RowTree:
    if dtype is None:
        return literal(None, None)
    if depth == 0 or (signature is None and not nested and draw(st.integers(0, 2)) == 0):
        names = [name for name, column_type in schema.items() if column_type is dtype]
        if names and draw(st.integers(0, 3)) > 0:
            return column(draw(st.sampled_from(names)))
        return literal(draw(st.none() | expression_value(dtype)), dtype)

    force_child = signature is not None and depth > 1
    if signature is None:
        signature = draw(st.sampled_from([item for item in SIGNATURES if item.output is dtype]))
    typed_children = [i for i, child_type in enumerate(signature.inputs) if child_type is not None]
    nested_index = draw(st.sampled_from(typed_children)) if force_child and typed_children else -1
    children = [
        draw(row_trees(schema, child_type, depth - 1, nested=index == nested_index))
        for index, child_type in enumerate(signature.inputs)
    ]
    replacement = None
    if signature.operation == "fill":
        payload = expression_value(dtype)
        replacement = (
            draw(st.none() | payload) if signature.inputs[0] is not None else draw(payload)
        )
    tree = apply_signature(signature, children, replacement)
    return replace(tree, expr=tree.expr.alias("inner")) if draw(st.integers(0, 4)) == 0 else tree


SCHEMA = {
    "a": Int64,
    "b": Int64,
    "f": Float64,
    "g": Float64,
    "p": Boolean,
    "s": String,
    "c": Categorical,
}


def assert_matches_rows(
    source: mf.DataFrame, tree: RowTree, dtype: DType, *, rows: Sequence[Row] | None = None
) -> None:
    before = frame_snapshot(source)
    if rows is None:
        rows = source.to_dicts()
    else:
        assert [tuple(map(logical_value, row.values())) for row in rows] == before[2]
    columns = {name: column_of(source[name]) for name in source.columns}

    def evaluate() -> Column | Scalar:
        return evaluate_expr(tree.expr, columns, height=source.height)

    def select() -> mf.DataFrame:
        return source.select(tree.expr.alias("out"))

    try:
        try:
            expected = tree.read(rows)
        except ReferenceError as expected_failure:
            assert_fails(evaluate, mf.ComputeError, str(expected_failure))
            assert_fails(select, mf.ComputeError, str(expected_failure))
            return

        actual = evaluate()
        assert actual.dtype is dtype
        if tree.columnar:
            assert isinstance(actual, Column)
            actual.check_invariants()
            assert list(map(logical_value, actual.to_list())) == list(map(logical_value, expected))
        else:
            assert isinstance(actual, Scalar)
            assert logical_value(actual.value) == logical_value(expected[0])
            expected = expected * source.height

        projected = select()
        assert projected.shape == (source.height, 1)
        assert projected.schema == {"out": dtype}
        assert_frame_consistent(projected)
        assert list(map(logical_value, projected["out"].to_list())) == list(
            map(logical_value, expected)
        )
    finally:
        assert frame_snapshot(source) == before


@pytest.mark.parametrize("operation", ROOTS)
@given(data=st.data(), height=expression_height())
def test_pp4_typed_trees_match_independent_row_model(
    operation: str, data: st.DataObject, height: int
) -> None:
    signature = data.draw(st.sampled_from([s for s in SIGNATURES if s.operation == operation]))
    cells = {
        name: data.draw(
            st.lists(st.none() | expression_value(dtype), min_size=height, max_size=height)
        )
        for name, dtype in SCHEMA.items()
    }
    tree = data.draw(row_trees(SCHEMA, signature.output, 3, signature=signature))
    rows = [dict(zip(cells, row, strict=True)) for row in zip(*cells.values(), strict=True)]
    assert_matches_rows(mf.DataFrame(cells, schema=SCHEMA), tree, signature.output, rows=rows)


@pytest.mark.parametrize("denominator", [0.0, -0.0], ids=["positive-zero", "negative-zero"])
def test_pp4_signed_division(denominator: float) -> None:
    source = mf.DataFrame({"x": [1.0, -1.0, 0.0, -0.0, inf, -inf, nan, None]})
    tree = apply_signature(
        Signature("div", Float64, (Float64, Float64)),
        [column("x"), literal(denominator, Float64)],
    )
    assert_matches_rows(source, tree, Float64)


def test_pp4_signed_zero_results() -> None:
    source = mf.DataFrame({"x": [0.0, -0.0, None]})
    negated = apply_signature(Signature("neg", Float64, (Float64,)), [column("x")])
    product_tree = apply_signature(
        Signature("mul", Float64, (Float64, Int64)), [negated, literal(-1, Int64)]
    )
    assert_matches_rows(source, product_tree, Float64)


@pytest.mark.parametrize("operation", COMPARISONS)
def test_pp4_exact_numeric_comparison(operation: str) -> None:
    source = mf.DataFrame(
        {
            "i": [2**53 + 1, -(2**53 + 1), 0, 0, None],
            "f": [float(2**53), -float(2**53), nan, -0.0, inf],
        }
    )
    tree = apply_signature(
        Signature(operation, Boolean, (Int64, Float64)), [column("i"), column("f")]
    )
    assert_matches_rows(source, tree, Boolean)


@pytest.mark.parametrize("operation", KLEENE)
def test_pp4_kleene_cartesian_table(operation: str) -> None:
    pairs = list(product([True, False, None], repeat=2))
    source = mf.DataFrame(
        {"a": [a for a, _ in pairs], "b": [b for _, b in pairs]},
        schema={"a": Boolean, "b": Boolean},
    )
    tree = apply_signature(
        Signature(operation, Boolean, (Boolean, Boolean)), [column("a"), column("b")]
    )
    assert_matches_rows(source, tree, Boolean)


@pytest.mark.parametrize("height", [0, 1])
def test_pp4_scalar_validation_is_independent_of_frame_height(height: int) -> None:
    source = mf.DataFrame({"i": [0] * height}, schema={"i": Int64})
    scalar = apply_signature(Signature("neg", Int64, (Int64,)), [literal(-(2**63), Int64)])
    assert_matches_rows(source, scalar, Int64)
    combined = apply_signature(Signature("add", Int64, (Int64, Int64)), [column("i"), scalar])
    assert_matches_rows(source, combined, Int64)
    null = literal(None, Int64)
    assert_matches_rows(source, null, Int64)
    assert_matches_rows(source, apply_signature(Signature("fill", Int64, (Int64,)), [null]), Int64)


@pytest.mark.parametrize(
    ("operation", "value", "operand"),
    [("add", 2**63 - 1, 1), ("sub", -(2**63), 1), ("mul", 2**62, 2)],
)
def test_pp4_checked_integer_overflow(operation: str, value: int, operand: int) -> None:
    source = mf.DataFrame({"i": [None, value]}, schema={"i": Int64})
    tree = apply_signature(
        Signature(operation, Int64, (Int64, Int64)), [column("i"), literal(operand, Int64)]
    )
    assert_matches_rows(source, tree, Int64)
    assert_matches_rows(source.head(0), tree, Int64)


CAST_VALUES: dict[DType, list[CellValue]] = {
    Int64: [None, -(2**63), 2**53, 0],
    Float64: [None, -0.0, float(-(2**63)), 2.0],
    Boolean: [None, True, False],
    String: [None, "+12", "-0", "001"],
    Categorical: [None, "猫", ""],
}


@pytest.mark.parametrize(
    ("source_dtype", "target"),
    [(source, target) for target, sources in CAST_SOURCES.items() for source in sources if source],
)
def test_pp4_supported_cast_matrix(source_dtype: DType, target: DType) -> None:
    source = mf.DataFrame({"x": CAST_VALUES[source_dtype]}, schema={"x": source_dtype})
    tree = apply_signature(Signature("cast", target, (source_dtype,)), [column("x")])
    assert_matches_rows(source, tree, target)


@pytest.mark.parametrize(
    ("source_dtype", "target", "value"),
    [
        (Int64, Float64, 2**53 + 1),
        (Float64, Int64, float(2**63)),
        (Float64, Int64, 1.5),
        (String, Int64, "1.0"),
        (String, Int64, str(2**63)),
        (String, Float64, "nan"),
        (String, Float64, "inf"),
        (String, Float64, "1e400"),
        (String, Float64, "1e-400"),
    ],
)
def test_pp4_strict_cast_rejections(source_dtype: DType, target: DType, value: CellValue) -> None:
    source = mf.DataFrame({"x": [None, value]}, schema={"x": source_dtype})
    tree = apply_signature(Signature("cast", target, (source_dtype,)), [column("x")])
    assert_matches_rows(source, tree, target)
