"""Independent dtype and rewrite contracts for expressions through public frame entry points."""

import operator
from collections.abc import Callable, Sequence
from functools import partial
from itertools import product
from math import inf, isnan, nan

import pytest
from helpers import assert_fails, column_of
from hypothesis import example, given
from hypothesis import strategies as st
from strategies import frame_snapshot, scalar_bits

from miniframe import (
    Boolean,
    Categorical,
    CellValue,
    ColumnNotFoundError,
    ComputeError,
    DataFrame,
    DType,
    Expr,
    Float64,
    Int64,
    LazyFrame,
    SchemaError,
    String,
    col,
    lit,
)
from miniframe.eval import evaluate_expr
from miniframe.expr import Scalar
from miniframe.expr_schema import grouped_operand_types
from miniframe.lazy.optimizer import fold_constants, optimize_plan
from miniframe.lazy.schema import Schema, Schemas, is_total_output, result_dtype, total_dtype

type Frame = DataFrame | LazyFrame
type Pipeline = Callable[[Frame], Frame]
type Failure = tuple[type[Exception], str]
type Binary = Callable[[Expr, Expr], Expr]

DTYPES = (Int64, Float64, Boolean, String, Categorical)
COMPARISONS: dict[str, Binary] = {
    "eq": operator.eq,
    "ne": operator.ne,
    "lt": operator.lt,
    "le": operator.le,
    "gt": operator.gt,
    "ge": operator.ge,
}
ARITHMETIC: dict[str, Binary] = {
    "add": operator.add,
    "sub": operator.sub,
    "mul": operator.mul,
    "div": operator.truediv,
}
LOGIC: dict[str, Binary] = {"and": operator.and_, "or": operator.or_}
DOMAINS = {
    Int64: "number",
    Float64: "number",
    Boolean: "boolean",
    String: "text",
    Categorical: "text",
}
SAMPLE: dict[DType, CellValue] = {
    Int64: 2,
    Float64: 2.0,
    Boolean: True,
    String: "2",
    Categorical: "2",
}
OTHER: dict[DType, CellValue] = {
    Int64: -3,
    Float64: -3.0,
    Boolean: False,
    String: "é",
    Categorical: "é",
}
A, B = col("a"), col("b")
NULL = lit(None)


def binary_cases(operators: dict[str, Binary]) -> list[object]:
    return [
        pytest.param(op, a, b, id=f"{op}-{a.value}-{b.value}")
        for op, a, b in product(operators, DTYPES, DTYPES)
    ]


def assert_result(
    frame: DataFrame, schema: dict[str, DType], rows: Sequence[tuple[CellValue, ...]]
) -> None:
    assert list(frame.schema.items()) == list(schema.items())
    assert frame.columns == list(schema)
    assert frame.shape == (len(rows), len(schema))

    def contract_value(value: CellValue) -> object:
        return (float, "NaN") if isinstance(value, float) and isnan(value) else scalar_bits(value)

    assert [tuple(map(contract_value, row)) for row in frame.rows()] == [
        tuple(map(contract_value, row)) for row in rows
    ]


def assert_modes(
    df: DataFrame,
    build: Pipeline,
    expected: dict[str, DType] | Failure,
    rows: Sequence[tuple[CellValue, ...]] = (),
) -> None:
    before = frame_snapshot(df)
    query = build(df.lazy())
    assert isinstance(query, LazyFrame)
    original = query.explain(optimize=False)
    query.explain(optimize=True)
    operations = (lambda: build(df), partial(query.collect, optimize=False), query.collect)
    eager_bits = None
    for run in operations:
        if isinstance(expected, tuple):
            assert_fails(run, *expected, df)
        else:
            actual = run()
            assert isinstance(actual, DataFrame)
            assert_result(actual, expected, rows)
            bits = [tuple(map(scalar_bits, row)) for row in actual.rows()]
            if eager_bits is None:
                eager_bits = bits
            assert bits == eager_bits
        assert frame_snapshot(df) == before
    assert query.explain(optimize=False) == original


def assert_expression(
    df: DataFrame,
    expr: Expr,
    expected: DType | Failure,
    values: Sequence[CellValue] = (),
    *,
    metadata: bool = True,
) -> None:
    named = expr.alias("result")
    query = df.lazy().select(named)
    result = {"result": expected} if isinstance(expected, DType) else expected
    assert_modes(df, lambda f: f.select(named), result, [(v,) for v in values])

    folded = fold_constants(named)
    source: Schema = dict(df.schema)
    for candidate in (named, folded):
        if isinstance(expected, DType):
            assert result_dtype(candidate, source) in (None, expected)
            if metadata:
                [operand] = grouped_operand_types((candidate,), df.schema)
                assert operand.dtype is expected
                actual = evaluate_expr(
                    candidate, {name: column_of(df[name]) for name in df.columns}, height=df.height
                )
                assert operand.scalar is isinstance(actual, Scalar)
        elif metadata:
            assert_fails(partial(grouped_operand_types, (candidate,), df.schema), *expected, df)

    proof = total_dtype(folded, source)
    if proof is not None:
        assert proof is expected
    if isinstance(expected, DType):
        for plan in (query._plan, optimize_plan(query._plan)):
            schema = Schemas().of(plan)
            assert schema is not None
            assert list(schema) == ["result"]
            assert schema["result"] in (None, expected)


def comparison_error(a: DType, b: DType) -> Failure:
    return SchemaError, f"cannot compare {a.value} with {b.value}"


def compare_cell(op: str, a: CellValue, b: CellValue) -> CellValue:
    if a is None or b is None:
        return None
    # Python compares mixed integers/floats without rounding the integer first and follows IEEE.
    return getattr(operator, op)(a, b)


def pair_frame(
    a: DType, b: DType, left: Sequence[CellValue], right: Sequence[CellValue]
) -> DataFrame:
    return DataFrame(
        {"row": range(len(left)), "a": left, "b": right}, schema={"row": Int64, "a": a, "b": b}
    )


def assert_unused(
    df: DataFrame, expr: Expr, expected: Failure | None, *, pruned: bool = True
) -> None:
    unused = expr.alias("unused")
    for project in (
        lambda f: f.select("row", unused),
        lambda f: f.with_columns(unused),
    ):

        def build(f: Frame, project: Pipeline = project) -> Frame:
            return project(f).select("row")

        assert_modes(df, build, expected or {"row": Int64}, [(i,) for i in range(df.height)])
        if expected is None and pruned:
            query = build(df.lazy())
            assert isinstance(query, LazyFrame)
            assert "unused" not in query.explain()


@pytest.mark.parametrize(("op", "a", "b"), binary_cases(COMPARISONS))
def test_comparison_contract(op: str, a: DType, b: DType) -> None:
    left = [SAMPLE[a], OTHER[a], None, SAMPLE[a], SAMPLE[a]]
    right = [OTHER[b], SAMPLE[b], SAMPLE[b], None, SAMPLE[b]]
    df = pair_frame(a, b, left, right)
    expr = COMPARISONS[op](A, B)
    valid = DOMAINS[a] == DOMAINS[b]
    error = None if valid else comparison_error(a, b)
    values = [compare_cell(op, x, y) for x, y in zip(left, right, strict=True)] if valid else []
    positive_control = (op, a, b) in (
        ("gt", Int64, Int64),
        ("eq", Int64, Float64),
        ("eq", Boolean, Boolean),
        ("eq", String, Categorical),
    )
    assert_unused(df, expr, error, pruned=positive_control)
    assert_expression(df, expr, error or Boolean, values)

    # Keep the comparison in the final schema so only predicate movement can hide this error.
    def barrier(f: Frame) -> Frame:
        return f.select("row", expr.alias("compared")).filter(col("row") < 0)

    assert_modes(df, barrier, error or {"row": Int64, "compared": Boolean})
    if positive_control:
        query = barrier(df.lazy())
        assert isinstance(query, LazyFrame)
        assert query.explain().splitlines()[1].strip() == "FILTER [(col('row') < lit(0))]"


# Each row gives the actual operand representations and the explicit reference values.
@pytest.mark.parametrize(
    ("a", "b", "left", "right", "x", "y", "error"),
    [
        (Categorical, String, A, B, "é", "𐍈", None),
        (String, Categorical, A, B, "𐍈", "e\u0301", None),
        (Categorical, String, A, lit("é"), "𐍈", "é", None),
        (String, Categorical, lit("é").cast(Categorical), B, "é", "𐍈", None),
        (Int64, Categorical, A, lit("é").cast(Categorical), 2, "é", (Int64, String)),
        (Categorical, Int64, lit("é").cast(Categorical), B, "é", 2, (String, Int64)),
        (Int64, Categorical, A, NULL.cast(Categorical), 2, None, (Int64, Categorical)),
        (Categorical, Int64, NULL.cast(Categorical), B, None, 2, (Categorical, Int64)),
        (Int64, Int64, A, NULL.cast(Float64), 2, None, None),
        (Categorical, Boolean, A, NULL, "é", None, None),
        (Boolean, Categorical, NULL, B, None, "é", None),
        (Categorical, Int64, lit("é").cast(Categorical), lit(1), "é", 1, (Categorical, Int64)),
        (Int64, Categorical, lit(1), lit("é").cast(Categorical), 1, "é", (Int64, String)),
        (Int64, Int64, lit(2), NULL.cast(Int64), 2, None, None),
        (String, String, lit("é"), lit("e\u0301"), "é", "e\u0301", None),
        (Boolean, Boolean, NULL, NULL, None, None, None),
    ],
    ids=[
        "category-string",
        "string-category",
        "category-raw",
        "raw-category",
        "column-raw-category-error",
        "raw-category-column-error",
        "column-typed-null-category-error",
        "typed-null-category-column-error",
        "compatible-typed-null",
        "column-bare-null",
        "bare-null-column",
        "materialized-left-category",
        "raw-right-category",
        "scalar-typed-null",
        "unicode-scalars",
        "two-bare-nulls",
    ],
)
def test_comparison_operand_forms(
    a: DType,
    b: DType,
    left: Expr,
    right: Expr,
    x: CellValue,
    y: CellValue,
    error: tuple[DType, DType] | None,
) -> None:
    expr = left < right
    df = pair_frame(a, b, [x], [y])
    for frame in (df, df.head(0)):
        assert_expression(
            frame,
            expr,
            comparison_error(*error) if error else Boolean,
            [compare_cell("lt", x, y)] * frame.height if error is None else (),
        )


@pytest.mark.parametrize("op", COMPARISONS)
def test_comparison_numeric_boundaries(op: str) -> None:
    low, high = -(2**63), 2**63 - 1
    integers = [low, high, 2**53 + 1, -(2**53 + 1), low, high, 0, None]
    floats = [float(low), float(high), float(2**53), -float(2**53), -inf, inf, -0.0, nan]
    floating = [nan, nan, inf, -inf, -0.0, 0.0, None]
    other = [nan, 1.0, inf, inf, 0.0, -0.0, nan]
    for a, b, left, right in (
        (Int64, Float64, integers, floats),
        (Float64, Int64, floats, integers),
        (Float64, Float64, floating, other),
        (Int64, Int64, [low, high, None], [high, low, high]),
    ):
        df = pair_frame(a, b, left, right)
        values = [compare_cell(op, x, y) for x, y in zip(left, right, strict=True)]
        assert_expression(df, COMPARISONS[op](A, B), Boolean, values)


@pytest.mark.parametrize(("a", "b"), [(Categorical, String), (Boolean, Int64), (Int64, Float64)])
def test_comparison_all_null_columns(a: DType, b: DType) -> None:
    frame = pair_frame(a, b, [None, None], [None, None])
    valid = DOMAINS[a] == DOMAINS[b]
    assert_expression(frame, A == B, Boolean if valid else comparison_error(a, b), [None, None])


NUMERIC = (Int64, Float64)
ARITHMETIC_VALUES: dict[str, tuple[CellValue, CellValue]] = {
    "add": (4, -1),
    "sub": (0, -5),
    "mul": (4, -6),
    "div": (1.0, -1.5),
}


def numeric_error(dtype: DType) -> Failure:
    return SchemaError, f"expected numeric dtype, got {dtype.value}"


@pytest.mark.parametrize(("op", "a", "b"), binary_cases(ARITHMETIC))
def test_arithmetic_contract(op: str, a: DType, b: DType) -> None:
    df = pair_frame(a, b, [SAMPLE[a], OTHER[a], None], [SAMPLE[b], SAMPLE[b], None])
    expr = ARITHMETIC[op](A, B)
    invalid = next((dtype for dtype in (a, b) if dtype not in NUMERIC), None)
    if invalid is not None:
        assert_expression(df, expr, numeric_error(invalid))
        return
    dtype = Int64 if op != "div" and a is b is Int64 else Float64
    first, second = ARITHMETIC_VALUES[op]
    assert first is not None and second is not None
    assert_expression(
        df,
        expr,
        dtype,
        [float(first), float(second), None] if dtype is Float64 else [first, second, None],
    )


@pytest.mark.parametrize(
    ("expr", "expected", "values"),
    [
        pytest.param(A + NULL, Int64, [None, None], id="bare-right"),
        pytest.param(NULL - A, Int64, [None, None], id="bare-left"),
        pytest.param(A * NULL.cast(Float64), Float64, [None, None], id="typed-mixed"),
        pytest.param(NULL.cast(Int64) / A, Float64, [None, None], id="typed-divide"),
        pytest.param(
            NULL + NULL,
            (SchemaError, "arithmetic on two untyped nulls requires a numeric dtype"),
            [],
            id="two-bare",
        ),
        pytest.param(
            A + lit(True), (SchemaError, "expected a numeric operand, got bool"), [], id="raw-bool"
        ),
        pytest.param(
            lit("2").cast(Categorical) - A,
            (SchemaError, "expected a numeric operand, got str"),
            [],
            id="raw-category",
        ),
        pytest.param(
            A + NULL.cast(Categorical), numeric_error(Categorical), [], id="typed-null-category"
        ),
        pytest.param(lit(True) * lit(2), numeric_error(Boolean), [], id="materialized-bool"),
        pytest.param(NULL.cast(Int64) + NULL, Int64, [None, None], id="typed-and-bare"),
        pytest.param(A + lit(2.5), Float64, [4.5, None], id="raw-numeric"),
    ],
)
def test_arithmetic_operand_forms(
    expr: Expr, expected: DType | Failure, values: list[CellValue]
) -> None:
    df = DataFrame({"a": [2, None]}, schema={"a": Int64})
    assert_expression(df, expr, expected, values)
    assert_expression(df.head(0), expr, expected)


@pytest.mark.parametrize(
    ("expr", "values"),
    [
        (A / B, [inf, -inf, nan, nan, -0.0, -0.0, nan]),
        (A * B, [0.0, -0.0, -0.0, inf, -0.0, -0.0, nan]),
    ],
    ids=["divide", "multiply"],
)
def test_arithmetic_ieee(expr: Expr, values: list[CellValue]) -> None:
    frame = pair_frame(
        Float64,
        Float64,
        [1.0, 1.0, 0.0, inf, -0.0, 0.0, nan],
        [0.0, -0.0, -0.0, inf, 2.0, -2.0, 2.0],
    )
    assert_expression(frame, expr, Float64, values)


def boolean_error(dtype: DType) -> Failure:
    return SchemaError, f"expected Boolean dtype, got {dtype.value}"


KLEENE: dict[str, list[CellValue]] = {
    "and": [True, False, None, False, False, False, None, False, None],
    "or": [True, True, True, True, False, None, True, None, None],
}


@pytest.mark.parametrize(("op", "a", "b"), binary_cases(LOGIC))
def test_boolean_contract(op: str, a: DType, b: DType) -> None:
    expr = LOGIC[op](A, B)
    invalid = next((dtype for dtype in (a, b) if dtype is not Boolean), None)
    if invalid is not None:
        # Include the decisive Boolean on either side to rule out short-circuiting.
        left = [True, False, None] if a is Boolean else [SAMPLE[a], OTHER[a], None]
        right = [True, False, None] if b is Boolean else [SAMPLE[b], OTHER[b], None]
        df = pair_frame(a, b, left, right)
        assert_unused(df, expr, boolean_error(invalid))
        assert_expression(df, expr, boolean_error(invalid))
        return
    pairs = list(product((True, False, None), repeat=2))
    df = pair_frame(a, b, [x for x, _ in pairs], [y for _, y in pairs])
    assert_expression(df, expr, Boolean, KLEENE[op])
    assert_unused(df, expr, None)


@pytest.mark.parametrize(("null", "typed"), [(NULL, False), (NULL.cast(Boolean), True)])
def test_boolean_null_operands(null: Expr, typed: bool) -> None:
    df = DataFrame({"a": [True, False, None]}, schema={"a": Boolean})
    for expr, values in (
        (A & null, [None, False, None]),
        (null | A, [True, None, None]),
        (~null, [None, None, None]),
        (null & lit(False), [False, False, False]),
        (lit(True) | null, [True, True, True]),
    ):
        assert_expression(df, expr, Boolean, values)
    expr = lit(False) & NULL.cast(Int64 if typed else String)
    assert_expression(df, expr, boolean_error(Int64 if typed else String))


UNARY: dict[str, Callable[[Expr], Expr]] = {
    "neg": operator.neg,
    "not": operator.invert,
    "is_null": Expr.is_null,
    "is_not_null": Expr.is_not_null,
}


@pytest.mark.parametrize("op", UNARY)
@pytest.mark.parametrize("dtype", DTYPES)
def test_unary_contract(op: str, dtype: DType) -> None:
    df = DataFrame({"a": [SAMPLE[dtype], None]}, schema={"a": dtype})
    expr = UNARY[op](A)
    if op == "neg":
        if dtype in NUMERIC:
            assert_expression(df, expr, dtype, [-2 if dtype is Int64 else -2.0, None])
        else:
            assert_expression(df, expr, numeric_error(dtype))
    elif op == "not":
        if dtype is Boolean:
            assert_expression(df, expr, Boolean, [False, None])
        else:
            assert_expression(df, expr, boolean_error(dtype))
    else:
        assert_expression(df, expr, Boolean, [op == "is_not_null", op == "is_null"])


CAST_VALUES: dict[DType, dict[DType, CellValue]] = {
    Int64: {Int64: 2, Float64: 2.0},
    Float64: {Int64: 2, Float64: 2.0},
    Boolean: {Int64: 1, Boolean: True},
    String: {Int64: 2, Float64: 2.0, String: "2", Categorical: "2"},
    Categorical: {String: "2", Categorical: "2"},
}


@pytest.mark.parametrize("source", DTYPES)
@pytest.mark.parametrize("target", DTYPES)
def test_cast_contract(source: DType, target: DType) -> None:
    df = DataFrame({"a": [SAMPLE[source], None]}, schema={"a": source})
    expr = A.cast(target)
    allowed = CAST_VALUES[source]
    if target in allowed:
        assert_expression(df, expr, target, [allowed[target], None])
        assert_expression(df.head(0), expr, target)
        assert_expression(df, NULL.cast(source).cast(target), target, [None, None])
    else:
        error = ComputeError, f"cannot cast {source.value} to {target.value}"
        assert_expression(df, expr, error)
        assert_expression(df.head(0), expr, error)
        assert_expression(df, NULL.cast(source).cast(target), error)


FILL_VALUES: dict[DType, tuple[CellValue, ...]] = {
    Int64: (-3,),
    Float64: (-3.0,),
    Boolean: (False,),
    String: ("é",),
    Categorical: ("é",),
}


@pytest.mark.parametrize("dtype", DTYPES)
@pytest.mark.parametrize("replacement", [-3, -3.0, False, "é", None])
def test_fill_contract(dtype: DType, replacement: CellValue) -> None:
    df = DataFrame({"a": [SAMPLE[dtype], None]}, schema={"a": dtype})
    expr = A.fill_null(replacement)
    compatible = replacement is None or any(
        type(replacement) is type(value) for value in FILL_VALUES[dtype]
    )
    if compatible:
        assert_expression(df, expr, dtype, [SAMPLE[dtype], replacement])
        assert_expression(df.head(0), expr, dtype)
        assert_expression(df, NULL.cast(dtype).fill_null(replacement), dtype, [replacement] * 2)
    else:
        error = (
            SchemaError,
            f"{dtype.value} cannot store {type(replacement).__name__} at position 0",
        )
        for frame in (df, df.head(0), df.head(1)):
            assert_expression(frame, expr, error)
        assert_expression(df, NULL.cast(dtype).fill_null(replacement), error)


@pytest.mark.parametrize("dtype", (Int64, Float64, Boolean, String))
def test_untyped_fill_adopts_replacement_dtype(dtype: DType) -> None:
    assert_expression(
        DataFrame({"row": [0, 1]}), NULL.fill_null(SAMPLE[dtype]), dtype, [SAMPLE[dtype]] * 2
    )


OVERFLOW: Failure = (ComputeError, "Int64 overflow")
PARSE: Failure = (ComputeError, "String to Int64 at position 0: expected a decimal integer")
MISSING: Failure = (ColumnNotFoundError, "column not found: 'missing'")
ADVERSARIAL = DataFrame(
    {
        "row": [0, 1],
        "a": [2**63 - 1, -(2**63)],
        "b": [1, 2],
        "wide": [2**53 + 1, 0],
        "f": [1.5, -0.0],
        "s": ["bad", "1"],
        "category": ["é", None],
        "flag": [True, None],
    },
    schema={
        "row": Int64,
        "a": Int64,
        "b": Int64,
        "wide": Int64,
        "f": Float64,
        "s": String,
        "category": Categorical,
        "flag": Boolean,
    },
)


@pytest.mark.parametrize(
    ("expr", "error"),
    [
        pytest.param(A + B, OVERFLOW, id="add-overflow"),
        pytest.param(A - B, OVERFLOW, id="subtract-overflow"),
        pytest.param(A * 2, OVERFLOW, id="multiply-overflow"),
        pytest.param(-A, OVERFLOW, id="negate-min"),
        pytest.param(col("s").cast(Int64), PARSE, id="parse-integer"),
        pytest.param(
            col("s").cast(Float64),
            (ComputeError, "String to Float64 at position 0: expected a decimal number"),
            id="parse-float",
        ),
        pytest.param(
            col("wide").cast(Float64),
            (ComputeError, "Int64 to Float64 at position 0: integer loses precision in Float64"),
            id="lossy-int-to-float",
        ),
        pytest.param(
            col("f").cast(Int64),
            (ComputeError, "Float64 to Int64 at position 0: expected a finite integral value"),
            id="fractional-float-to-int",
        ),
        pytest.param(
            lit(float(2**63)).cast(Int64),
            (ComputeError, "Float64 to Int64 at position 0: outside Int64 range"),
            id="float-to-int-range",
        ),
        pytest.param(
            A.fill_null("bad"),
            (SchemaError, "Int64 cannot store str at position 0"),
            id="fill-invalid",
        ),
        pytest.param(col("missing"), MISSING, id="missing"),
        pytest.param(col("missing").is_not_null(), MISSING, id="missing-child"),
        pytest.param((A + B).is_null(), OVERFLOW, id="overflow-child"),
        pytest.param(~(A > col("s").cast(Int64)), PARSE, id="cast-below-not"),
        pytest.param(
            (A == col("s")) & lit(False), comparison_error(Int64, String), id="comparison-below-and"
        ),
        pytest.param(
            lit(True) | (A == col("s")), comparison_error(Int64, String), id="comparison-below-or"
        ),
        pytest.param((lit(2**63 - 1) + 1).is_null(), OVERFLOW, id="failed-constant-child"),
        pytest.param(
            lit(None).fill_null(None),
            (SchemaError, "an untyped null needs a dtype to broadcast"),
            id="untyped-output",
        ),
    ],
)
def test_failing_expression_remains_observable(expr: Expr, error: Failure) -> None:
    df = ADVERSARIAL
    assert_unused(df, expr, error)
    assert_expression(df, expr, error, metadata=False)


@pytest.mark.parametrize(
    ("first", "second", "error"),
    [
        (col("s").cast(Int64), A > col("s"), PARSE),
        (A + B, A > col("s"), OVERFLOW),
        (A > col("s"), col("s").cast(Int64), comparison_error(Int64, String)),
    ],
    ids=["cast-first", "overflow-first", "comparison-first"],
)
def test_first_projection_error_survives(first: Expr, second: Expr, error: Failure) -> None:
    for project in (
        lambda f: f.select("row", first.alias("first"), second.alias("second")),
        lambda f: f.with_columns(first.alias("first"), second.alias("second")),
    ):

        def build(f: Frame, project: Pipeline = project) -> Frame:
            return project(f).filter(col("row") < 0).select("row")

        assert_modes(ADVERSARIAL, build, error)
    assert_modes(ADVERSARIAL, lambda f: f.select((first == second).alias("result")), error)


def test_unsafe_filters_preserve_the_rows_seen_by_later_predicates() -> None:
    df = DataFrame({"row": [0, 1, 2], "s": ["bad", "1", "2"], "a": [2**63 - 1, 0, 2]})
    for later in (col("s").cast(Int64) > 0, A + 1 > 0):

        def guarded(f: Frame, later: Expr = later) -> Frame:
            return f.filter(col("row") > 0).filter(later).select("row")

        assert_modes(df, guarded, {"row": Int64}, [(1,), (2,)])
    assert_modes(df, lambda f: f.filter(col("s").cast(Int64) > 0).filter(col("row") < 0), PARSE)
    assert_modes(
        df, lambda f: f.filter(col("row") < 0).filter(A > col("s")), comparison_error(Int64, String)
    )


def test_arithmetic_precision_and_negation() -> None:
    df = DataFrame(
        {"a": [2**53 + 1, 2**63 - 1, None], "f": [-0.0, 0.0, None]},
        schema={"a": Int64, "f": Float64},
    )
    assert_expression(df, A - 1, Int64, [2**53, 2**63 - 2, None])
    assert_expression(df, A + 0.0, Float64, [float(2**53), float(2**63), None])
    assert_expression(df, -col("f"), Float64, [0.0, -0.0, None])


@pytest.mark.parametrize(
    ("expr", "dtype", "values", "safe_output"),
    [
        (lit(-0.0), Float64, [-0.0, -0.0], True),
        (NULL.cast(Int64), Int64, [None, None], True),
        (lit("é"), String, ["é", "é"], False),
        (lit("é").cast(Categorical), Categorical, ["é", "é"], False),
        (col("s").alias("text"), String, ["bad", "1"], True),
        (col("category"), Categorical, ["é", None], True),
        (col("category") < col("s"), Boolean, [False, None], True),
        (col("flag") & (B > NULL.cast(Float64)), Boolean, [None, None], True),
        (~col("flag") | col("flag").is_null(), Boolean, [False, True], True),
    ],
    ids=[
        "fixed",
        "typed-null",
        "string",
        "category",
        "string-copy",
        "category-copy",
        "text-compare",
        "boolean-and",
        "boolean-or",
    ],
)
def test_positive_totality_proofs(
    expr: Expr, dtype: DType, values: list[CellValue], safe_output: bool
) -> None:
    for df in (ADVERSARIAL, ADVERSARIAL.head(0)):
        folded = fold_constants(expr)
        source: Schema = dict(df.schema)
        assert total_dtype(folded, source) is dtype
        assert is_total_output(folded, source) is safe_output
        assert_expression(df, expr, dtype, values[: df.height])


def test_string_scalar_evaluation_and_materialization_have_distinct_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    df = DataFrame({"row": [0, 1]})
    expr = lit("é!")
    monkeypatch.setattr("miniframe.column._INT32_MAX", 5)
    assert evaluate_expr(expr, {}, height=df.height) == Scalar("é!", String)
    source: Schema = dict(df.schema)
    assert total_dtype(expr, source) is String
    assert_unused(df, expr, (ComputeError, "String byte offset exceeds signed 32-bit range"))
    assert not is_total_output(expr, source)


def test_projection_to_zero_columns_preserves_height_and_errors() -> None:
    df = ADVERSARIAL
    assert_modes(df, lambda f: f.select("row", (A > B).alias("unused")).select(), {}, [(), ()])
    assert_modes(
        df,
        lambda f: f.select("row", (A > col("s")).alias("unused")).select(),
        comparison_error(Int64, String),
    )


REDUCTIONS: dict[str, tuple[DType | None, bool]] = {
    # None preserves the input type. The flag denotes numeric-only reductions.
    "sum": (None, True),
    "mean": (Float64, True),
    "min": (None, False),
    "max": (None, False),
    "count": (Int64, False),
    "len": (Int64, False),
    "n_unique": (Int64, False),
    "std": (Float64, True),
    "var": (Float64, True),
    "first": (None, False),
    "last": (None, False),
}


def repeated_sample_reductions(dtype: DType) -> dict[str, tuple[CellValue, CellValue]]:
    """Reduction of two identical valid cells, and of a single null cell."""
    sample = SAMPLE[dtype]
    return {
        "sum": (4.0, 0.0) if dtype is Float64 else (4, 0),
        "mean": (2.0, None),
        "min": (sample, None),
        "max": (sample, None),
        "count": (2, 0),
        "len": (2, 1),
        "n_unique": (1, 1),
        "std": (0.0, None),
        "var": (0.0, None),
        "first": (sample, None),
        "last": (sample, None),
    }


def reduction_frame(dtype: DType) -> DataFrame:
    return DataFrame(
        {"key": [1, 0, 1], "a": [SAMPLE[dtype], None, SAMPLE[dtype]]},
        schema={"key": Int64, "a": dtype},
    )


@pytest.mark.parametrize("op", REDUCTIONS)
@pytest.mark.parametrize("dtype", DTYPES)
def test_reduction_result_contract(op: str, dtype: DType) -> None:
    df = reduction_frame(dtype)
    expr: Expr = getattr(A, op)()
    partitioned = expr.over("key")
    output = REDUCTIONS[op][0] or dtype
    numeric = REDUCTIONS[op][1]

    def grouped(f: Frame) -> Frame:
        return f.group_by("key").agg(expr.alias("reduced"))

    if numeric and dtype not in NUMERIC:
        error = SchemaError, f"{op} requires a numeric operand, got {dtype.value}"
        assert_expression(df, expr, error)
        assert_expression(df, partitioned, error, metadata=False)
        assert_modes(df, grouped, error)
        return

    valid, null = repeated_sample_reductions(dtype)[op]
    ordinary = 3 if op == "len" else 2 if op == "n_unique" else valid
    assert_expression(df, expr, output, [ordinary] * df.height)
    assert_expression(df.head(0), expr, output)
    assert_expression(df, partitioned, output, [valid, null, valid], metadata=False)
    assert_modes(df, grouped, {"key": Int64, "reduced": output}, [(1, valid), (0, null)])


WINDOWS: dict[str, Callable[[Expr], Expr]] = {
    "cum_sum": Expr.cum_sum,
    "cum_min": Expr.cum_min,
    "cum_max": Expr.cum_max,
    "rolling_sum": lambda e: e.rolling_sum(2, 1),
    "rolling_mean": lambda e: e.rolling_mean(2, 1),
    "rolling_min": lambda e: e.rolling_min(2, 1),
    "rolling_max": lambda e: e.rolling_max(2, 1),
    "rank_average": lambda e: e.rank("average"),
    "rank_min": lambda e: e.rank("min"),
    "rank_max": lambda e: e.rank("max"),
    "rank_dense": lambda e: e.rank("dense"),
    "rank_ordinal": lambda e: e.rank("ordinal"),
    "shift": lambda e: e.shift(1),
}


def window_values(op: str, dtype: DType) -> tuple[DType, Sequence[CellValue], Sequence[CellValue]]:
    sample = SAMPLE[dtype]
    two, four = (2.0, 4.0) if dtype is Float64 else (2, 4)
    match op:
        case "cum_sum":
            return dtype, [two, None, four], [two, None, four]
        case "rolling_sum":
            return dtype, [two, two, two], [two, None, four]
        case "rolling_mean":
            return Float64, [2.0, 2.0, 2.0], [2.0, None, 2.0]
        case "cum_min" | "cum_max":
            return dtype, [sample, None, sample], [sample, None, sample]
        case "rolling_min" | "rolling_max":
            return dtype, [sample, sample, sample], [sample, None, sample]
        case "rank_average":
            return Float64, [1.5, None, 1.5], [1.5, None, 1.5]
        case "rank_min" | "rank_dense":
            return Int64, [1, None, 1], [1, None, 1]
        case "rank_max":
            return Int64, [2, None, 2], [2, None, 2]
        case "rank_ordinal":
            return Int64, [1, None, 2], [1, None, 2]
        case "shift":
            return dtype, [None, sample, None], [None, None, sample]
    raise AssertionError(op)


@pytest.mark.parametrize("op", WINDOWS)
@pytest.mark.parametrize("dtype", DTYPES)
def test_window_result_contract(op: str, dtype: DType) -> None:
    df = reduction_frame(dtype)
    expr = WINDOWS[op](A)
    partitioned = expr.over("key")

    def grouped(f: Frame) -> Frame:
        return f.group_by("key").agg(expr.last().alias("reduced"))

    if op in ("cum_sum", "rolling_sum", "rolling_mean") and dtype not in NUMERIC:
        reduction = op.split("_")[1]
        error = SchemaError, f"{reduction} requires a numeric operand, got {dtype.value}"
        assert_expression(df, expr, error)
        assert_expression(df, partitioned, error, metadata=False)
        assert_modes(df, grouped, error)
        return

    output, ordinary, scattered = window_values(op, dtype)
    assert_expression(df, expr, output, ordinary)
    assert_expression(df.head(0), expr, output)
    assert_expression(df, partitioned, output, scattered, metadata=False)
    assert_modes(df, grouped, {"key": Int64, "reduced": output}, [(1, scattered[2]), (0, None)])


@pytest.mark.parametrize(
    ("expr", "dtype", "value", "known_null", "literal_bool"),
    [
        pytest.param(NULL, None, None, True, None, id="bare-null"),
        pytest.param(lit(True), Boolean, True, False, True, id="literal-bool"),
        pytest.param(NULL.cast(Int64), Int64, None, True, None, id="typed-null"),
        pytest.param(NULL.fill_null(None), None, None, True, None, id="bare-fill"),
        pytest.param(NULL.fill_null(2), Int64, 2, False, None, id="typed-fill"),
        pytest.param(lit(True) & NULL, Boolean, None, True, None, id="literal-neutral"),
        pytest.param((lit(1) + 1 == 2) & NULL, Boolean, None, False, None, id="computed-neutral"),
        pytest.param(~(lit(False) | lit(False)), Boolean, True, False, None, id="nested-bool"),
        pytest.param(NULL < NULL, Boolean, None, True, None, id="null-comparison"),
        pytest.param(
            lit("a").cast(Categorical) == lit("a"),
            Boolean,
            True,
            False,
            None,
            id="category-comparison",
        ),
        pytest.param(lit("a").cast(Categorical), Categorical, "a", False, None, id="category-cast"),
        pytest.param(NULL.is_null(), Boolean, True, False, None, id="null-predicate"),
        pytest.param(
            NULL.cast(Float64).fill_null(-0.0), Float64, -0.0, False, None, id="typed-fill-zero"
        ),
    ],
)
def test_folded_metadata_preserves_valid_constant_contract(
    expr: Expr, dtype: DType | None, value: CellValue, known_null: bool, literal_bool: bool | None
) -> None:
    df = DataFrame({"key": [1, 0, 1]})
    folded = fold_constants(expr)
    for candidate in (expr, folded):
        [metadata] = grouped_operand_types((candidate,), {})
        assert (metadata.dtype, metadata.scalar, metadata.known_null, metadata.literal_bool) == (
            dtype,
            True,
            known_null,
            literal_bool,
        )
        actual = evaluate_expr(candidate, {}, height=0)
        assert isinstance(actual, Scalar)
        assert actual.dtype is dtype
        assert scalar_bits(actual.value) == scalar_bits(value)
    if dtype is None:
        assert_expression(
            df, expr, (SchemaError, "an untyped null needs a dtype to broadcast"), metadata=False
        )
    else:
        assert_expression(df, expr, dtype, [value] * df.height)
        assert_expression(df, expr.first().over("key"), dtype, [value] * df.height, metadata=False)
        assert_modes(
            df,
            lambda f: f.group_by("key").agg(expr.first().alias("result")),
            {"key": Int64, "result": dtype},
            [(1, value), (0, value)],
        )


@pytest.mark.parametrize(
    ("neutral", "grouped_error"),
    [
        (lit(True), numeric_error(Boolean)),
        (lit(1) + 1 == 2, (SchemaError, "expected a numeric operand, got bool")),
    ],
    ids=["direct-neutral", "computed-neutral"],
)
def test_grouped_and_ordinary_constant_null_diagnostics(
    neutral: Expr, grouped_error: Failure
) -> None:
    df = reduction_frame(Int64)
    expr = A + (neutral & NULL.cast(Boolean))
    assert_expression(df, expr, numeric_error(Boolean), metadata=False)
    assert_expression(df, expr.first().over("key"), numeric_error(Boolean), metadata=False)
    assert_modes(df, lambda f: f.group_by("key").agg(expr.first()), grouped_error)
    # A failing earlier data operand precedes this error in select and over. The grouped
    # metadata pass still reports the deterministic schema error first.
    failing = (col("s").cast(Int64) + (neutral & NULL.cast(Boolean))).first()
    df = df.with_columns(lit("bad").alias("s"))
    for over in (failing, failing.over("key")):
        assert_expression(df, over, PARSE, metadata=False)
    assert_modes(df, lambda f: f.group_by("key").agg(failing), grouped_error)


@given(
    op=st.sampled_from(tuple(COMPARISONS | ARITHMETIC | LOGIC)),
    a=st.sampled_from(DTYPES),
    b=st.sampled_from(DTYPES),
    form=st.sampled_from(("columns", "left-scalar", "right-scalar")),
    indices=st.lists(st.tuples(st.integers(0, 2), st.integers(0, 2)), max_size=6),
    null_check=st.booleans(),
)
@example(op="gt", a=Int64, b=Categorical, form="right-scalar", indices=[(0, 0)], null_check=True)
@example(op="div", a=Int64, b=Int64, form="columns", indices=[(0, 1), (2, 0)], null_check=False)
@example(op="or", a=Boolean, b=Int64, form="left-scalar", indices=[], null_check=True)
def test_generated_operator_contract(
    op: str, a: DType, b: DType, form: str, indices: list[tuple[int, int]], null_check: bool
) -> None:
    left_domain = (SAMPLE[a], OTHER[a], None)
    right_domain = (SAMPLE[b], OTHER[b], None)
    left = [left_domain[i] for i, _ in indices]
    right = [right_domain[i] for _, i in indices]
    df = pair_frame(a, b, left, right)

    left_expr, right_expr = A, B
    left_type, right_type = a, b
    if form == "left-scalar":
        left_expr = lit(SAMPLE[a])
        left = [SAMPLE[a]] * df.height
        left_type = String if a is Categorical else a
    if form == "right-scalar":
        right_expr = lit(SAMPLE[b])
        right = [SAMPLE[b]] * df.height
        right_type = String if b is Categorical else b

    expected: DType | Failure
    values: list[CellValue] = []
    pairs = list(zip(left, right, strict=True))
    if op in COMPARISONS:
        expected = Boolean if DOMAINS[a] == DOMAINS[b] else comparison_error(left_type, right_type)
        if expected is Boolean:
            values = [compare_cell(op, x, y) for x, y in pairs]
    elif op in ARITHMETIC:
        expected = Int64 if a is b is Int64 and op != "div" else Float64
        for dtype, raw in ((a, form == "left-scalar"), (b, form == "right-scalar")):
            if dtype not in NUMERIC:
                expected = (
                    (SchemaError, f"expected a numeric operand, got {type(SAMPLE[dtype]).__name__}")
                    if raw
                    else numeric_error(dtype)
                )
                break
        else:
            values = [
                None
                if x is None or y is None
                else getattr(operator, {"div": "truediv"}.get(op, op))(x, y)
                for x, y in pairs
            ]
    else:
        invalid = next((dtype for dtype in (left_type, right_type) if dtype is not Boolean), None)
        expected = boolean_error(invalid) if invalid else Boolean
        if expected is Boolean:
            truth_pairs = list(product((True, False, None), repeat=2))
            truth = dict(zip(truth_pairs, KLEENE[op], strict=True))
            values = [truth[x, y] for x, y in pairs]  # type: ignore[index]
    expr = (COMPARISONS | ARITHMETIC | LOGIC)[op](left_expr, right_expr).alias("inner")
    if null_check:
        expr = expr.is_null()
        if isinstance(expected, DType):
            expected = Boolean
            values = [value is None for value in values]
    assert_expression(df, expr, expected, values)
    assert_unused(df, expr, expected if isinstance(expected, tuple) else None, pruned=False)


def test_unary_nulls_and_constant_overflow() -> None:
    df = DataFrame({"row": [0, 1]})
    assert_expression(df, -NULL.cast(Int64), Int64, [None, None])
    assert_expression(df, -NULL, (SchemaError, "an untyped null needs a dtype to broadcast"))
    assert_expression(df, NULL.is_not_null(), Boolean, [False, False])
    assert_expression(df, -lit(-(2**63)), OVERFLOW, metadata=False)
    assert_expression(df.head(0), (-lit(-(2**63))).is_not_null(), OVERFLOW, metadata=False)


def test_numeric_casts_preserve_exact_values_and_signed_zero() -> None:
    df = DataFrame(
        {"a": [-(2**63), 2**53 + 2, None], "s": ["-0", ".25e1", None]},
        schema={"a": Int64, "s": String},
    )
    assert_expression(df, A.cast(Float64), Float64, [float(-(2**63)), float(2**53 + 2), None])
    assert_expression(df, col("s").cast(Float64), Float64, [-0.0, 2.5, None])
