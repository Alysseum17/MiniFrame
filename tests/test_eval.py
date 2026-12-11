import operator
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from math import inf, isnan, nan, sqrt
from typing import get_type_hints

import polars as pl
import pytest
from helpers import assert_fails, number
from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import Row, tree_cases

import miniframe as mf
import miniframe.column as column_storage
from miniframe import (
    Boolean,
    Categorical,
    CellValue,
    ColumnNotFoundError,
    ComputeError,
    DType,
    Expr,
    Float64,
    Int64,
    SchemaError,
    ShapeError,
    String,
    col,
    lit,
)
from miniframe.column import Column
from miniframe.dtype import INT64_MAX, INT64_MIN
from miniframe.eval import Scalar, Value, broadcast_scalar, evaluate_expr
from miniframe.expr import referenced_columns
from miniframe.expr_schema import grouped_operand_types
from miniframe.kernels import arithmetic, compare, logic
from miniframe.ops.window import RankMethod

RANK_METHODS: tuple[RankMethod, ...] = ("average", "dense", "max", "min", "ordinal")


def assert_column(result: Value, dtype: DType, values: Sequence[CellValue]) -> None:
    assert isinstance(result, Column)
    assert result.dtype is dtype
    assert len(result) == len(values)
    assert result.null_count == values.count(None)
    assert result.to_list() == values


@pytest.mark.parametrize(
    ("expr", "dtype", "expected"),
    [
        (col("a") + col("b"), Int64, [11, None, 33]),
        ((col("a") + 1) * 2, Int64, [4, None, 8]),
        (10 - col("a"), Int64, [9, None, 7]),
        (10 / col("a"), Float64, [10.0, None, 10 / 3]),
        (col("a") / col("b"), Float64, [0.1, None, 0.1]),
        (-(col("a") * 3), Int64, [-3, None, -9]),
        ((col("a") - 5) / (col("b") + 1), Float64, [-4 / 11, None, -2 / 31]),
        (col("a").fill_null(0), Int64, [1, 0, 3]),
        ((col("a") + col("b")).fill_null(100), Int64, [11, 100, 33]),
        (col("a").is_null(), Boolean, [False, True, False]),
        (col("a").is_not_null(), Boolean, [True, False, True]),
        (col("a") > 2, Boolean, [False, None, True]),
        ((col("a") > 0) & (col("b") < 25), Boolean, [True, None, False]),
        (col("a") + col("b").sum(), Int64, [61, None, 63]),
        (col("a") - col("a"), Int64, [0, None, 0]),
        (col("a").alias("inner").cast(Float64).alias("outer"), Float64, [1.0, None, 3.0]),
    ],
)
def test_numeric_context(expr: Expr, dtype: DType, expected: list[CellValue]) -> None:
    columns = {"a": Column([1, None, 3], Int64), "b": Column([10, 20, 30], Int64)}
    assert_column(evaluate_expr(expr, columns, height=3), dtype, expected)
    assert_column(columns["a"], Int64, [1, None, 3])
    assert_column(columns["b"], Int64, [10, 20, 30])


@pytest.mark.parametrize("height", [0, 3])
@pytest.mark.parametrize(
    ("expr", "dtype", "expected"),
    [
        (lit(10), Int64, 10),
        (lit(None), None, None),
        (lit(2) + lit(3), Int64, 5),
        (lit(10) / 4, Float64, 2.5),
        (lit(1) / -0.0, Float64, -inf),
        (lit("Kyiv") != "Lviv", Boolean, True),
        (lit(2.0) == lit(2), Boolean, True),
        ((lit(None) == lit(None)).alias("unknown"), Boolean, None),
        (lit(None) >= 1, Boolean, None),
        (lit(None) + 1, Int64, None),
        (lit(2) / None, Float64, None),
        (lit(None) & False, Boolean, False),
        (True | lit(None), Boolean, True),
        (lit(None) | lit(None), Boolean, None),
        (~lit(None), Boolean, None),
        (-lit(3), Int64, -3),
        (lit(None).cast(Categorical), Categorical, None),
        (lit("Kyiv").cast(Categorical), Categorical, "Kyiv"),
        (lit("12").cast(Int64), Int64, 12),
        (lit(None).fill_null(False), Boolean, False),
        (lit(None).fill_null(None), None, None),
        (lit(5).fill_null(0), Int64, 5),
        (lit(None).is_null(), Boolean, True),
        (lit(False).is_not_null(), Boolean, True),
    ],
)
def test_scalar_expressions(
    height: int, expr: Expr, dtype: DType | None, expected: CellValue
) -> None:
    result = evaluate_expr(expr, {}, height=height)
    assert result == Scalar(expected, dtype)
    assert type(result.value) is type(expected)


@pytest.mark.parametrize(
    ("expr", "dtype", "expected"),
    [
        pytest.param(lit(None) == "wide", Boolean, None, id="compare"),
        pytest.param(lit("wide").cast(String), String, "wide", id="cast"),
        pytest.param(lit("wide").fill_null(""), String, "wide", id="fill"),
    ],
)
def test_scalar_text_needs_only_one_cell_of_string_storage(
    monkeypatch: pytest.MonkeyPatch, expr: Expr, dtype: DType, expected: CellValue
) -> None:
    monkeypatch.setattr(column_storage, "_INT32_MAX", 4)
    selected = mf.DataFrame({"row": [0]}).select(expr.alias("out"))
    assert selected.schema == {"out": dtype}
    assert selected.rows() == [(expected,)]


@pytest.mark.parametrize("height", [0, 1, 2, 17])
@pytest.mark.parametrize(
    ("scalar", "dtype"),
    [
        (Scalar(1), Int64),
        (Scalar(-0.0), Float64),
        (Scalar(False), Boolean),
        (Scalar("Київ"), String),
        (Scalar("B", Categorical), Categorical),
        *((Scalar(None, dtype), dtype) for dtype in DType),
    ],
)
def test_broadcast_scalar(height: int, scalar: Scalar, dtype: DType) -> None:
    assert_column(broadcast_scalar(scalar, height=height), dtype, [scalar.value] * height)


def test_broadcast_errors() -> None:
    assert_fails(
        lambda: broadcast_scalar(Scalar(None), height=0),
        SchemaError,
        "an untyped null needs a dtype to broadcast",
    )
    assert_fails(
        lambda: broadcast_scalar(Scalar(2), height=-1), ShapeError, "height must be nonnegative"
    )
    assert_fails(
        lambda: Scalar(None, "Int64"),  # type: ignore[arg-type]
        SchemaError,
        "unsupported scalar dtype: 'Int64'",
    )
    assert_fails(lambda: Scalar(True, Int64), SchemaError, "Int64 cannot store bool")
    assert_fails(lambda: Scalar(2**63, Int64), ComputeError, "Int64 overflow")


@pytest.mark.parametrize(
    ("expr", "dtype", "expected"),
    [
        (col("a").sum(), Int64, 4),
        ((col("a") * 2).mean(), Float64, 4.0),
        (col("a").min(), Int64, 1),
        (col("a").max(), Int64, 3),
        (col("a").count(), Int64, 2),
        (col("a").len(), Int64, 3),
        (col("a").n_unique(), Int64, 3),
        (col("a").std(), Float64, sqrt(2)),
        (col("a").var(), Float64, 2.0),
        (col("a").first(), Int64, None),
        (col("a").last().alias("last"), Int64, 3),
        (col("a").mean() + col("a").sum(), Float64, 6.0),
    ],
)
def test_global_reductions(expr: Expr, dtype: DType, expected: CellValue) -> None:
    result = evaluate_expr(expr, {"a": Column([None, 1, 3], Int64)}, height=3)
    assert result == Scalar(expected, dtype)
    assert type(result.value) is type(expected)


@pytest.mark.parametrize("height", [0, 3])
def test_empty_and_all_null_reductions(height: int) -> None:
    columns = {"a": Column([None] * height, Float64)}
    for op, expected in {
        "sum": Scalar(0.0),
        "mean": Scalar(None, Float64),
        "min": Scalar(None, Float64),
        "max": Scalar(None, Float64),
        "count": Scalar(0),
        "len": Scalar(height),
        "n_unique": Scalar(int(height > 0)),
        "std": Scalar(None, Float64),
        "var": Scalar(None, Float64),
        "first": Scalar(None, Float64),
        "last": Scalar(None, Float64),
    }.items():
        assert evaluate_expr(getattr(col("a"), op)(), columns, height=height) == expected
    assert evaluate_expr(lit(3).sum(), {}, height=height) == Scalar(3 * height)
    assert evaluate_expr(lit(None).cast(String).len(), {}, height=height) == Scalar(height)


@pytest.mark.parametrize("height", [0, 3])
def test_typed_null_operands(height: int) -> None:
    columns = {"ints": Column(range(height), Int64), "nulls": Column([None] * height, Float64)}
    null = col("nulls").mean()
    for expr in (col("ints") + null, null - col("ints"), col("ints") * lit(None).cast(Float64)):
        assert_column(evaluate_expr(expr, columns, height=height), Float64, [None] * height)
    assert_column(
        evaluate_expr(col("ints") == null, columns, height=height), Boolean, [None] * height
    )
    assert evaluate_expr(null + 1, columns, height=height) == Scalar(None, Float64)
    assert evaluate_expr(null.cast(Int64).fill_null(7), columns, height=height) == Scalar(7)
    assert evaluate_expr(1 + null, columns, height=height) == Scalar(None, Float64)
    with pytest.raises(SchemaError, match="^cannot compare Int64 with Boolean$"):
        evaluate_expr(col("ints") == lit(None).cast(Boolean), columns, height=height)


@pytest.mark.parametrize("dtype", [String, Categorical])
def test_text_and_category_values(dtype: DType) -> None:
    data = ["Kyiv", None, "Lviv", "Kyiv"]
    columns = {"city": Column(data, dtype)}
    city = col("city")
    for expr, expected in [
        (city == "Kyiv", [True, None, False, True]),
        (city >= lit("Lviv").cast(Categorical), [False, None, True, False]),
        ((city == "Kyiv") | (city == "Lviv"), [True, None, True, True]),
    ]:
        assert_column(evaluate_expr(expr, columns, height=4), Boolean, expected)
    assert_column(
        evaluate_expr(city.fill_null("Одеса"), columns, height=4),
        dtype,
        ["Kyiv", "Одеса", "Lviv", "Kyiv"],
    )
    assert evaluate_expr(city.min(), columns, height=4) == Scalar("Kyiv", dtype)
    assert evaluate_expr(city.n_unique(), columns, height=4) == Scalar(3)
    assert_column(columns["city"], dtype, data)


@pytest.mark.parametrize(
    "operation", [operator.eq, operator.ne, operator.lt, operator.le, operator.gt, operator.ge]
)
def test_comparison_boundaries(operation: Callable) -> None:
    values = [3, None, 5, 7]
    expr = operation(col("a"), 5)
    result = evaluate_expr(expr, {"a": Column(values, Int64)}, height=len(values))
    assert_column(result, Boolean, [None if v is None else operation(v, 5) for v in values])


def ieee_columns() -> dict[str, Column]:
    return {
        "f": Column([nan, None, inf, -0.0], Float64),
        "s": Column(["2", None, "-5", "0"], String),
    }


@pytest.mark.parametrize(
    ("make", "expected"),
    [
        pytest.param(lambda f: f == f, [False, None, True, True], id="nan-is-not-equal"),
        pytest.param(lambda f: f != f, [True, None, False, False], id="nan-is-unequal"),
        pytest.param(lambda f: f > 0, [False, None, True, False], id="negative-zero-not-positive"),
        pytest.param(lambda f: f.is_null(), [False, True, False, False], id="nan-is-not-null"),
    ],
)
def test_float_comparisons_follow_ieee(
    make: Callable[[Expr], Expr], expected: list[bool | None]
) -> None:
    assert_column(evaluate_expr(make(col("f")), ieee_columns(), height=4), Boolean, expected)


def test_zero_divided_by_zero_is_a_nan_scalar() -> None:
    quotient = evaluate_expr(lit(0) / 0, {}, height=0)
    assert isinstance(quotient, Scalar)
    assert isnan(number(quotient.value))


def test_string_cast_to_int64_parses_each_value() -> None:
    result = evaluate_expr(col("s").cast(Int64), ieee_columns(), height=4)
    assert_column(result, Int64, [2, None, -5, 0])


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (col("f") & False, [False, False, False]),
        (col("f") | True, [True, True, True]),
        (~col("f"), [False, None, True]),
        (None & col("f"), [None, None, False]),
        (col("f") | None, [True, None, None]),
        (col("f").fill_null(True), [True, True, False]),
        (col("f").fill_null(False), [True, False, False]),
    ],
)
def test_boolean_context(expr: Expr, expected: list[CellValue]) -> None:
    data = [True, None, False]
    columns = {"f": Column(data, Boolean)}
    assert_column(evaluate_expr(expr, columns, height=3), Boolean, expected)
    assert_column(columns["f"], Boolean, data)


def test_reuse_and_context_validation() -> None:
    expr = (col("a") + col("a")).alias("doubled")
    for values in ([], [1], [2, None, 5]):
        columns = {"a": Column(values, Int64)}
        expected = [None if v is None else 2 * v for v in values]
        assert_column(evaluate_expr(expr, columns, height=len(values)), Int64, expected)
        assert_column(columns["a"], Int64, values)
    missing: defaultdict[str, Column] = defaultdict(lambda: Column([], Int64))
    with pytest.raises(ColumnNotFoundError) as caught:
        evaluate_expr(col("first") + col("second"), missing, height=0)
    assert isinstance(caught.value, SchemaError)
    assert str(caught.value) == "column not found: 'first'"
    assert dict(missing) == {}


@pytest.mark.parametrize(
    ("columns", "height", "error", "message"),
    [
        pytest.param({}, -1, ShapeError, "height must be nonnegative", id="negative-height"),
        pytest.param({}, True, TypeError, "height must be an int", id="boolean-height"),
        pytest.param({}, 1.5, TypeError, "height must be an int", id="float-height"),
        pytest.param([], 1, TypeError, "expected a mapping of names to Columns", id="nonmapping"),
        pytest.param(
            {"unused": []}, 0, TypeError, "expected a Column for 'unused'", id="noncolumn"
        ),
        pytest.param(
            {7: Column([], Int64)},
            0,
            SchemaError,
            "column name must be a string",
            id="nonstring-column-name",
        ),
        pytest.param(
            {"right": Column([], Int64), "wrong": Column([1], Int64)},
            0,
            ShapeError,
            "column 'wrong' has length 1, expected 0",
            id="mismatched-column-length",
        ),
    ],
)
def test_reject_invalid_context_even_for_literal(
    columns: Mapping[str, Column], height: int, error: type[Exception], message: str
) -> None:
    assert_fails(lambda: evaluate_expr(lit(10), columns, height=height), error, message)


@pytest.mark.parametrize(
    ("expr", "error", "message"),
    [
        pytest.param(lit(INT64_MAX) + 1, ComputeError, "Int64 overflow", id="scalar-overflow"),
        pytest.param(-lit(INT64_MIN), ComputeError, "Int64 overflow", id="negation-overflow"),
        pytest.param(col("a") + INT64_MAX, ComputeError, "Int64 overflow", id="column-overflow"),
        pytest.param(
            lit("oops").cast(Int64),
            ComputeError,
            "String to Int64 at position 0: expected a decimal integer",
            id="invalid-decimal",
        ),
        pytest.param(
            lit(None).cast(Boolean).cast(String),
            ComputeError,
            "cannot cast Boolean to String",
            id="unsupported-null-cast",
        ),
        pytest.param(
            col("a") + "text",
            SchemaError,
            "expected a numeric operand, got str",
            id="text-addition",
        ),
        pytest.param(
            True - col("a"),
            SchemaError,
            "expected a numeric operand, got bool",
            id="boolean-subtraction",
        ),
        pytest.param(
            col("a") | False, SchemaError, "expected Boolean dtype, got Int64", id="integer-or"
        ),
        pytest.param(~col("a"), SchemaError, "expected Boolean dtype, got Int64", id="integer-not"),
        pytest.param(
            col("a") == lit(False),
            SchemaError,
            "cannot compare Int64 with Boolean",
            id="mixed-comparison",
        ),
        pytest.param(
            lit("x").mean(),
            SchemaError,
            "mean requires a numeric operand, got String",
            id="text-mean",
        ),
        pytest.param(
            lit(None) - None,
            SchemaError,
            "arithmetic on two untyped nulls requires a numeric dtype",
            id="null-subtraction",
        ),
        pytest.param(
            -lit(None),
            SchemaError,
            "an untyped null needs a dtype to broadcast",
            id="null-negation",
        ),
        pytest.param(
            lit(None).sum(),
            SchemaError,
            "an untyped null needs a dtype to broadcast",
            id="null-sum",
        ),
        pytest.param(
            col("a").fill_null(0.0),
            SchemaError,
            "Int64 cannot store float at position 0",
            id="integer-fill-with-float",
        ),
        pytest.param(
            lit(True).fill_null(1),
            SchemaError,
            "Boolean cannot store int at position 0",
            id="boolean-fill-with-int",
        ),
        pytest.param(
            lit(0).cast(Boolean),
            ComputeError,
            "cannot cast Int64 to Boolean",
            id="integer-to-boolean-cast",
        ),
        pytest.param(
            None, TypeError, "expected an expression built with col() or lit()", id="nonexpression"
        ),
    ],
)
def test_invalid_computations(expr: Expr, error: type[Exception], message: str) -> None:
    columns = {"a": Column([1], Int64)}
    assert_fails(lambda: evaluate_expr(expr, columns, height=1), error, message)
    assert_column(columns["a"], Int64, [1])


def test_boolean_literal_ordering_returns_boolean_scalar() -> None:
    result = evaluate_expr(lit(False) < lit(True), {}, height=1)
    assert result == Scalar(True, Boolean)


@settings(deadline=None)
@given(data=st.data(), numeric=st.sampled_from([Int64, Float64]), predicate=st.booleans())
def test_generated_trees_match_rows_and_polars(
    data: st.DataObject, numeric: DType, predicate: bool
) -> None:
    dtype = Boolean if predicate else numeric
    tree = data.draw(tree_cases(dtype, numeric, depth=3))
    numbers: st.SearchStrategy[int | float] = st.integers(-8, 8)
    if numeric is Float64:
        numbers = numbers.map(lambda v: v / 4)
    samples = data.draw(
        st.lists(
            st.tuples(st.none() | numbers, st.none() | numbers, st.none() | st.booleans()),
            max_size=24,
        )
    )
    names = ("a", "b", "flag")
    rows: list[Row] = [dict(zip(names, row, strict=True)) for row in samples]
    values = {name: [row[name] for row in rows] for name in names}
    columns = {
        name: Column(xs, Boolean if name == "flag" else numeric) for name, xs in values.items()
    }
    expected = [tree.row_value(row) for row in rows]
    for _ in range(2):
        result = evaluate_expr(tree.expr, columns, height=len(rows))
        if tree.columnar:
            assert_column(result, dtype, expected)
        else:
            assert isinstance(result, Scalar)
            assert result == Scalar(tree.row_value({}), dtype)
            assert_column(broadcast_scalar(result, height=len(rows)), dtype, expected)

    pl_dtype = pl.Int64 if numeric is Int64 else pl.Float64
    frame = pl.DataFrame(values, schema={"a": pl_dtype, "b": pl_dtype, "flag": pl.Boolean})
    oracle = frame.with_columns(tree.polars.alias("result")).get_column("result")
    assert oracle.to_list() == expected
    assert oracle.dtype == (pl.Boolean if predicate else pl_dtype)
    for name, column in columns.items():
        assert_column(column, Boolean if name == "flag" else numeric, values[name])


@given(xs=st.lists(st.none() | st.integers(-10, 10), max_size=40))
def test_composed_kernels(xs: list[int | None]) -> None:
    column = Column(xs, Int64)
    mask = compare.gt(arithmetic.multiply(column, -2), 4)
    direct = logic.or_kleene(mask, compare.eq(column, 0))
    a = col("a")
    result = evaluate_expr((a * -2 > 4) | (a == 0), {"a": column}, height=len(xs))
    assert_column(result, Boolean, direct.to_list())
    assert_column(column, Int64, xs)


def test_public_exports_include_cell_value_and_group_by() -> None:
    assert {"CellValue", "GroupBy"} <= set(mf.__all__)
    assert get_type_hints(mf.Series.__getitem__)["return"] is mf.CellValue
    assert type(mf.DataFrame({"x": [1, None]}).group_by("x")) is mf.GroupBy


def test_untyped_null_cannot_broadcast() -> None:
    with pytest.raises(mf.SchemaError, match="^an untyped null needs a dtype to broadcast$"):
        mf.DataFrame({"x": [1, None]}).select(mf.lit(None))


def test_typed_null_broadcasts_to_the_frame_height() -> None:
    result = mf.DataFrame({"x": [1, None]}).select(mf.lit(None).cast(mf.Int64).alias("x"))
    assert result.schema == {"x": mf.Int64}
    assert result.rows() == [(None,), (None,)]


def test_filling_nulls_with_null_changes_nothing() -> None:
    source = mf.DataFrame({"x": [1, None]})
    assert source.select(mf.col("x").fill_null(None)).equals(source)
    assert source["x"].fill_null(None).equals(source["x"])


def test_ieee_nan_comparisons_and_exact_mixed_numeric_expressions() -> None:
    source = mf.DataFrame({"x": [nan, 0.0], "i": [2**53 + 1, 1], "f": [float(2**53), 1.0]})
    result = source.select(
        (mf.col("x") == mf.col("x")).alias("self_equal"),
        (mf.col("x") > 1.0).alias("greater"),
        (mf.col("i") == mf.col("f")).alias("mixed_equal"),
        (mf.col("i") > mf.col("f")).alias("mixed_greater"),
    )
    assert result.rows() == [(False, False, False, True), (True, False, True, False)]
    assert source.select(mf.col("x").n_unique()).rows() == [(2,), (2,)]


@pytest.mark.parametrize(
    ("expr", "dtype", "scalar"),
    [
        pytest.param(col("c").alias("label"), Categorical, False, id="category-column"),
        pytest.param(lit(None), None, True, id="bare-null"),
        pytest.param(lit(None).fill_null("x"), String, True, id="fill-bare-null"),
        pytest.param(lit(None).cast(Boolean), Boolean, True, id="typed-null"),
        pytest.param(col("b") & None, Boolean, False, id="kleene-column"),
        pytest.param(lit(None) | False, Boolean, True, id="kleene-scalar"),
        pytest.param(~col("b").first(), Boolean, True, id="scalar-not"),
        pytest.param((-col("i")).is_null(), Boolean, False, id="negate-null-mask"),
        pytest.param(col("s").first().is_not_null(), Boolean, True, id="scalar-null-mask"),
        pytest.param(lit(None) != lit(None), Boolean, True, id="compare-null-scalars"),
        pytest.param(col("c") > lit(None), Boolean, False, id="compare-bare-null"),
        pytest.param(col("s") >= col("c").last(), Boolean, False, id="category-scalar-comparison"),
        pytest.param(lit(None) + 2, Int64, True, id="scalar-add"),
        pytest.param(col("i") - None, Int64, False, id="column-subtract-null"),
        pytest.param(col("f") * col("i"), Float64, False, id="mixed-product"),
        pytest.param(col("i").sum() / 2, Float64, True, id="integer-division"),
        pytest.param(lit(None).cast(Float64) * col("i"), Float64, False, id="typed-null-promotion"),
        pytest.param(col("c").fill_null("x"), Categorical, False, id="category-fill"),
        pytest.param(col("s").cast(Int64).cum_sum(), Int64, False, id="cast-cumulative"),
        pytest.param(col("i").sum().rolling_mean(2, 0), Float64, False, id="rolling-scalar"),
        pytest.param(col("c").max().shift(-1), Categorical, False, id="shift-broadcast"),
        pytest.param(col("b").min().first(), Boolean, True, id="nested-extreme"),
        *[
            pytest.param(
                col("s").rank(method),
                Float64 if method == "average" else Int64,
                False,
                id=f"rank-{method}",
            )
            for method in RANK_METHODS
        ],
    ],
)
def test_group_operand_metadata_matches_execution(
    expr: Expr, dtype: DType | None, scalar: bool
) -> None:
    frame = mf.DataFrame(
        {"i": [1, None], "f": [2.5, 0.0], "b": [True, None], "s": ["3", None], "c": ["2", "1"]},
        schema={"c": Categorical},
    )
    [predicted] = grouped_operand_types([expr], frame.schema)
    actual = evaluate_expr(expr, frame._columns, height=frame.height)
    assert (predicted.dtype, predicted.scalar) == (dtype, scalar)
    assert (actual.dtype, isinstance(actual, Scalar)) == (dtype, scalar)


NULL_BOOL = lit(None).cast(Boolean)
TYPED_NULL = "expected numeric dtype, got Boolean"
RAW_BOOL = "expected a numeric operand, got bool"


@pytest.mark.parametrize(
    ("expr", "message"),
    [
        pytest.param(
            lit("x") + 1, "expected numeric dtype, got String", id="scalar-pair-materialized-left"
        ),
        pytest.param(
            lit(1) + "x", "expected a numeric operand, got str", id="scalar-pair-raw-right"
        ),
        pytest.param(
            lit(None) - True,
            "expected numeric dtype, got Boolean",
            id="scalar-pair-materialized-right",
        ),
        pytest.param(
            col("i") + lit(None).cast(String),
            "expected numeric dtype, got String",
            id="broadcast-typed-null",
        ),
        pytest.param(
            col("i") == lit("x").cast(Categorical),
            "cannot compare Int64 with String",
            id="raw-category",
        ),
        pytest.param(
            col("i") == lit(None).cast(Categorical),
            "cannot compare Int64 with Categorical",
            id="null-category",
        ),
        pytest.param(
            col("i").fill_null(True), "Int64 cannot store bool at position 0", id="strict-fill"
        ),
        pytest.param(-lit(None), "an untyped null needs a dtype to broadcast", id="negate-null"),
        *[
            pytest.param(col("i") + operand, message, id=f"known-null-{name}")
            for name, operand, message in [
                ("null-and-null", NULL_BOOL & NULL_BOOL, TYPED_NULL),
                ("null-and-true", NULL_BOOL & lit(True), TYPED_NULL),
                ("null-and-false", NULL_BOOL & lit(False), RAW_BOOL),
                ("null-or-false", NULL_BOOL | lit(False), TYPED_NULL),
                ("null-or-true", NULL_BOOL | lit(True), RAW_BOOL),
                ("null-comparison", lit(None).cast(Int64) == 1, TYPED_NULL),
                ("null-sum-comparison", lit(None).cast(Int64) + 1 == 1, TYPED_NULL),
                ("not-null", ~NULL_BOOL, TYPED_NULL),
            ]
        ],
    ],
)
def test_invalid_group_operand_uses_kernel_diagnostic(expr: Expr, message: str) -> None:
    frame = mf.DataFrame({"i": [1]})
    assert_fails(lambda: grouped_operand_types([expr], frame.schema), SchemaError, message)
    assert_fails(lambda: frame.select(expr), SchemaError, message, frame)
    assert_fails(
        lambda: frame.group_by("i").agg(expr.first().alias("out")), SchemaError, message, frame
    )


@pytest.mark.parametrize(
    ("expr", "dtype", "message"),
    [
        pytest.param((col("i") * 2).sum(), Int64, "Int64 overflow", id="product"),
        pytest.param(col("i").sum(), Int64, "Int64 overflow", id="final-sum"),
        pytest.param(
            col("s").cast(Int64).min(),
            Int64,
            "String to Int64 at position 0: expected a decimal integer",
            id="parse",
        ),
        pytest.param((lit(INT64_MAX) + 1).sum(), Int64, "Int64 overflow", id="scalar-on-empty"),
    ],
)
def test_metadata_valid_group_operand_can_fail_on_values(
    expr: Expr, dtype: DType, message: str
) -> None:
    frame = mf.DataFrame({"i": [2**62, 2**62], "k": [0, 0], "s": ["bad", "bad"]})
    [predicted] = grouped_operand_types([expr], frame.schema)
    assert (predicted.dtype, predicted.scalar) == (dtype, True)
    query = expr.alias("out")
    assert_fails(lambda: frame.group_by("k").agg(query), ComputeError, message, frame)
    empty = frame.head(0)
    if not referenced_columns(expr):
        assert_fails(lambda: empty.group_by("k").agg(query), ComputeError, message, empty)
    else:
        result = empty.group_by("k").agg(query)
        assert result.shape == (0, 2)
        assert result.schema["out"] is dtype


def test_group_operand_metadata_rejects_nested_over() -> None:
    expr = col("v").sum().over("k").shift(1).max()
    assert_fails(
        lambda: grouped_operand_types([expr], {"k": Int64, "v": Int64}),
        ShapeError,
        "over cannot be nested inside a grouped aggregate",
    )


FILL_FRAMES = [
    pytest.param(mf.DataFrame({"k": [0, 0], "f": [1.5, None]}), id="nullable"),
    pytest.param(mf.DataFrame({"k": [0, 0], "f": [1.5, -0.0]}), id="without-nulls"),
    pytest.param(mf.DataFrame(schema={"k": Int64, "f": Float64}), id="typed-empty"),
]


@pytest.mark.parametrize("frame", FILL_FRAMES)
@pytest.mark.parametrize(
    ("replacement", "kind"),
    [pytest.param(1, "int", id="int"), pytest.param(True, "bool", id="bool")],
)
def test_float_fill_requires_a_float_replacement(
    frame: mf.DataFrame, replacement: CellValue, kind: str
) -> None:
    message = f"Float64 cannot store {kind} at position 0"
    fill = col("f").fill_null(replacement)
    calls: list[Callable[[], object]] = [
        lambda: frame.select(fill),
        lambda: frame.with_columns(fill.alias("g")),
        lambda: frame.group_by("k").agg(fill.sum().alias("total")),
        lambda: frame.select(fill.sum().over("k")),
        lambda: frame["f"].fill_null(replacement),
    ]
    unused = frame.lazy().with_columns(fill.alias("unused")).select("k")
    calls += [partial(unused.collect, optimize=False), partial(unused.collect, optimize=True)]
    for call in calls:
        assert_fails(call, SchemaError, message, frame)


@pytest.mark.parametrize("frame", FILL_FRAMES)
def test_float_fill_accepts_floats_and_null(frame: mf.DataFrame) -> None:
    source = frame["f"].to_list()
    expected = [1.0 if value is None else value for value in source]
    for result in (
        frame.select(col("f").fill_null(1.0)),
        frame.lazy().select(col("f").fill_null(1.0)).collect(optimize=False),
        frame.lazy().select(col("f").fill_null(1.0)).collect(optimize=True),
    ):
        assert result.schema == {"f": Float64}
        assert list(map(repr, result["f"].to_list())) == list(map(repr, expected))
    assert frame.select(col("f").fill_null(None))["f"].to_list() == source
    filled = frame["f"].fill_null(-0.0).to_list()
    assert [repr(value) for value in filled] == [repr(-0.0 if v is None else v) for v in source]
