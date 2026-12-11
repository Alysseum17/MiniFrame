import operator
from collections.abc import Callable
from dataclasses import dataclass
from math import copysign, inf, isclose, isnan, nan
from typing import get_args

import polars as pl
import pytest
from helpers import assert_fails, column_of
from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import frame_snapshot, result_value

import miniframe.eval as evaluation
import miniframe.expr as syntax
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
    SchemaError,
    ShapeError,
    String,
    col,
    lit,
)
from miniframe.column import Column
from miniframe.dtype import INT64_MAX, INT64_MIN
from miniframe.eval import _reduce_within_groups, evaluate_grouped
from miniframe.expr import is_row_local, root_aggregation, walk
from miniframe.ops.groupby import Partition
from miniframe.ops.window import RankMethod

A = col("a")
NESTED_OVER = "^over cannot be nested inside a grouped aggregate$"
GROUPED_KEY = "^over keys cannot contain an aggregation or over$"


def sample() -> DataFrame:
    return DataFrame({"k": ["x", "x", "y", "y"], "a": [1, 2, 10, 20]})


def interleaved() -> DataFrame:
    return DataFrame({"k": ["x", "y", "x", "y", "x"], "a": [3, 10, None, 30, 1]})


def key_token(row: tuple[CellValue, ...]) -> tuple[object, ...]:
    return tuple("NaN" if isinstance(x, float) and isnan(x) else x for x in row)


def observed(value: CellValue) -> object:
    if isinstance(value, float):
        return "NaN" if isnan(value) else (float, value, copysign(1.0, value))
    return type(value), value


def reduced(df: DataFrame, expr: Expr, *keys: str | Expr) -> list[CellValue]:
    result = df.group_by(*keys or ("k",)).agg(expr.alias("out"))["out"]
    return result.to_list()


def spread(df: DataFrame, expr: Expr, *keys: str | Expr) -> list[CellValue]:
    result = df.select(expr.over(*keys or ("k",)).alias("out"))["out"]
    return result.to_list()


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        pytest.param((A - A.mean()).sum(), [0.0, 0.0], id="nested-mean"),
        pytest.param(A.sum().sum(), [6, 60], id="nested-sum-repeats-per-row"),
        pytest.param((A / A.sum()).max(), [2 / 3, 2 / 3], id="share-of-group-total"),
        pytest.param((A.max() - A.min()).first(), [1, 10], id="arithmetic-of-reductions"),
        pytest.param((A > A.mean()).cast(Int64).sum(), [1, 1], id="comparison-under-cast"),
        pytest.param(A.cum_sum().max(), [3, 30], id="cum-sum"),
        pytest.param(A.cum_max().first(), [1, 10], id="cum-max"),
        pytest.param(A.cum_min().last(), [1, 10], id="cum-min"),
        pytest.param(A.shift(1).first(), [None, None], id="shift-forward"),
        pytest.param(A.shift(-1).last(), [None, None], id="shift-backward"),
        pytest.param(A.rolling_sum(2).count(), [1, 1], id="rolling-window-restarts"),
        pytest.param(A.rolling_mean(2, 1).first(), [1.0, 10.0], id="rolling-mean"),
        pytest.param(A.rank().max(), [2.0, 2.0], id="rank"),
        pytest.param(A.rank("ordinal", True).first(), [2, 2], id="descending-rank"),
        pytest.param(A.shift(1).fill_null(0).cum_sum().last(), [1, 10], id="stacked-windows"),
        pytest.param((-A.alias("z").shift(1)).alias("m").sum(), [-1, -10], id="inner-aliases"),
        pytest.param(lit(1).cum_sum().sum(), [3, 3], id="literal-window"),
        pytest.param((A.sum().alias("s") + A).max(), [5, 50], id="reduction-under-alias"),
        pytest.param((A.sum() - A).min(), [1, 10], id="reduction-as-left-operand"),
        pytest.param((A - A.sum()).min(), [-2, -20], id="reduction-as-right-operand"),
        pytest.param((-A.sum()).first(), [-3, -30], id="reduction-under-negation"),
        pytest.param(A.sum().cast(Float64).first(), [3.0, 30.0], id="reduction-under-cast"),
        pytest.param(A.max().fill_null(0).first(), [2, 20], id="reduction-under-fill"),
    ],
)
def test_aggregates_see_only_their_group(expr: Expr, expected: list[CellValue]) -> None:
    df = sample()
    before = frame_snapshot(df)
    assert reduced(df, expr) == expected
    assert spread(df, expr) == [expected[0]] * 2 + [expected[1]] * 2
    assert frame_snapshot(df) == before


def test_literal_reductions_span_their_context() -> None:
    df = sample()
    assert df.select(lit(5).sum().alias("n"))["n"].to_list() == [20] * 4
    assert reduced(df, lit(5).sum()) == [10, 10]
    assert reduced(df, lit(1).len()) == [2, 2]
    assert spread(df, lit(1).len()) == [2] * 4


def test_interleaved_groups_keep_their_row_order() -> None:
    df = interleaved()
    assert reduced(df, A.cum_sum().last()) == [4, 40]
    assert reduced(df, A.shift(1).last()) == [None, 10]
    assert spread(df, A.shift(1).count()) == [1, 1, 1, 1, 1]
    assert spread(df, A.rolling_sum(2, 1).max()) == [3, 40, 3, 40, 3]


def test_composite_keys_partition_the_context() -> None:
    df = DataFrame({"k": [1, 1, 2, 1, 2], "j": ["p", "q", "p", "p", None], "a": [1, 2, 3, 4, 5]})
    expr = A.cum_sum().max()
    result = df.group_by("k", "j").agg(expr)
    assert result.rows() == [(1, "p", 5), (1, "q", 2), (2, "p", 3), (2, None, 5)]
    assert spread(df, expr, "k", "j") == [5, 2, 3, 5, 5]
    assert spread(df, expr, col("k"), col("j").is_null()) == [7, 7, 3, 7, 5]


def test_null_nan_and_signed_zero_keys_form_contexts() -> None:
    keys = [nan, None, -0.0, float("nan"), None, 0.0]
    df = DataFrame({"k": keys, "a": [1, 2, 4, 8, 16, 32]})
    result = df.group_by("k").agg(A.cum_sum().last())
    assert [observed(k) for k in result["k"].to_list()] == [observed(k) for k in (nan, None, -0.0)]
    assert result["a"].to_list() == [9, 18, 36]
    assert spread(df, A.shift(1).sum()) == [1, 2, 4, 1, 2, 4]


def test_computed_keys_are_evaluated_over_the_whole_frame() -> None:
    df = sample()
    key = (A > A.mean()).alias("large")
    assert df.group_by(key).agg(A.cum_sum().max()).rows() == [(False, 3), (True, 30)]
    assert spread(df, A.cum_sum().max(), A.shift(1).is_null()) == [1, 32, 32, 32]


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        pytest.param((A - A.mean()).sum(), 0.0, id="sum"),
        pytest.param(A.cum_sum().max(), None, id="max"),
        pytest.param(A.shift(1).first(), None, id="first"),
        pytest.param(A.rolling_sum(2, 0).sum(), 0, id="rolling-sum-without-minimum"),
        pytest.param(A.rank().count(), 0, id="rank"),
        pytest.param(A.shift(1).len(), 2, id="len"),
        pytest.param(A.cum_min().n_unique(), 1, id="n-unique"),
    ],
)
def test_all_null_operands(expr: Expr, expected: CellValue) -> None:
    df = DataFrame({"k": ["x", "x"], "a": [None, None]}, schema={"a": Int64})
    assert reduced(df, expr) == [expected]
    assert spread(df, expr) == [expected] * 2


def test_single_row_groups() -> None:
    df = DataFrame({"k": [3, 1, 2], "a": [5, None, 7]})
    result = df.group_by("k").agg(
        (A - A.mean()).sum().alias("centred"),
        A.shift(1).first().alias("previous"),
        A.rank().first().alias("rank"),
        A.cum_sum().var().alias("var"),
    )
    assert result.rows() == [
        (3, 0.0, None, 1.0, None),
        (1, 0.0, None, None, None),
        (2, 0.0, None, 1.0, None),
    ]


def test_mixed_aggregates_keep_order_names_and_schema() -> None:
    df = interleaved()
    result = df.group_by("k").agg(
        A.cum_sum().max().alias("peak"),
        A.sum(),
        (A - A.mean()).sum().alias("centred"),
        (A * 2).max().alias("twice"),
        A.shift(1).last().alias("previous"),
    )
    assert list(result.schema.items()) == [
        ("k", String),
        ("peak", Int64),
        ("a", Int64),
        ("centred", Float64),
        ("twice", Int64),
        ("previous", Int64),
    ]
    assert result.rows() == [("x", 4, 4, 0.0, 6, None), ("y", 40, 40, 0.0, 60, 10)]


@pytest.mark.parametrize("dtype", [String, Categorical])
def test_text_operands_are_evaluated_per_group(dtype: DType) -> None:
    df = DataFrame({"k": [1, 2, 1, 2], "s": ["я", "a", "", "猫"]}, schema={"s": dtype})
    result = df.group_by("k").agg(col("s").shift(1).last(), col("s").cum_max().last().alias("top"))
    assert result.schema == {"k": Int64, "s": dtype, "top": dtype}
    assert result.rows() == [(1, "я", "я"), (2, "a", "猫")]


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(lambda: A.cum_sum().max().alias("peak").over("k"), id="alias-before-over"),
        pytest.param(lambda: A.cum_sum().max().over("k").alias("peak"), id="alias-after-over"),
        pytest.param(
            lambda: A.cum_sum().max().alias("inner").alias("peak").over("k"), id="repeated-alias"
        ),
    ],
)
def test_over_aliases_name_the_output(build: Callable[[], Expr]) -> None:
    result = sample().with_columns(build())
    assert result.columns == ["k", "a", "peak"]
    assert result["peak"].to_list() == [3, 3, 30, 30]


def test_over_composes_with_row_local_operators() -> None:
    result = sample().select((A - (A - A.mean()).max().over("k")).alias("shifted"))
    assert result["shifted"].to_list() == [0.5, 1.5, 5.0, 15.0]


def test_overflow_is_confined_to_one_group() -> None:
    df = DataFrame({"k": [1, 2, 1, 2], "a": [INT64_MAX, INT64_MAX, 0, -1]})
    assert reduced(df, A.cum_sum().last()) == [INT64_MAX, INT64_MAX - 1]
    with pytest.raises(ComputeError, match="^Int64 overflow$"):
        df.select(A.cum_sum())


@pytest.mark.parametrize(
    "expr",
    [
        pytest.param(A.sum(), id="sum"),
        pytest.param(A.cum_sum().max(), id="cumulative"),
        pytest.param((A + 1).sum(), id="row-local"),
        pytest.param((A.max() + 1).first(), id="nested-reduction"),
    ],
)
@pytest.mark.parametrize("run", [reduced, spread])
def test_failed_evaluation_leaves_the_input_unchanged(
    run: Callable[[DataFrame, Expr], object], expr: Expr
) -> None:
    df = DataFrame({"k": ["x", "y", "y"], "a": [1, INT64_MAX, 1]})
    before = frame_snapshot(df)
    with pytest.raises(ComputeError, match="^Int64 overflow$"):
        run(df, expr)
    assert frame_snapshot(df) == before
    assert reduced(df, A.len()) == [1, 2]


@pytest.mark.parametrize(
    ("expr", "dtype"),
    [
        pytest.param((A - A.mean()).sum(), Float64, id="nested-mean"),
        pytest.param(A.sum().sum(), Int64, id="nested-sum"),
        pytest.param(A.cum_sum().max(), Int64, id="cumulative"),
        pytest.param(A.rolling_mean(3).last(), Float64, id="rolling"),
        pytest.param(A.rank().min(), Float64, id="average-rank"),
        pytest.param(A.rank("dense").min(), Int64, id="dense-rank"),
        pytest.param(A.shift(1).std(), Float64, id="shift"),
        pytest.param(col("c").shift(1).first(), Categorical, id="categorical"),
        pytest.param(col("b").shift(-1).last(), Boolean, id="boolean"),
        pytest.param(lit(None).cast(String).shift(1).last(), String, id="typed-null"),
        pytest.param((A * 2).sum(), Int64, id="row-local"),
    ],
)
def test_empty_frames_keep_the_output_schema(expr: Expr, dtype: DType) -> None:
    df = DataFrame(schema={"k": Int64, "a": Int64, "b": Boolean, "c": Categorical})
    expr = expr.alias("out")
    result = df.group_by("k").agg(expr)
    assert list(result.schema.items()) == [("k", Int64), ("out", dtype)]
    assert result.shape == (0, 2)
    windowed = df.select(expr.over("k"))
    assert windowed.schema == {"out": dtype}
    assert windowed.shape == (0, 1)


def test_zero_row_validation_is_skipped_when_groups_exist() -> None:
    expr = (lit(INT64_MIN) + (A.len() - 1)).first()
    assert reduced(sample(), expr) == [INT64_MIN + 1] * 2
    with pytest.raises(ComputeError, match="^Int64 overflow$"):
        reduced(sample().head(0), expr)


def test_grouped_variance_uses_extended_precision() -> None:
    df = DataFrame({"k": [1, 1], "x": [1.0, 1.0 + 2**-52]})
    assert reduced(df, col("x").var()) == [2**-105]
    assert spread(df, col("x").var()) == [2**-105] * 2


INVALID = [
    pytest.param(
        col("missing").shift(1).sum(), ColumnNotFoundError, "column not found: 'missing'", id="name"
    ),
    pytest.param(
        (A - col("missing").mean()).sum(),
        ColumnNotFoundError,
        "column not found: 'missing'",
        id="nested-name",
    ),
    pytest.param(
        (A + col("b").mean()).sum(),
        SchemaError,
        "mean requires a numeric operand, got Boolean",
        id="mean",
    ),
    pytest.param(
        col("b").shift(1).sum(),
        SchemaError,
        "sum requires a numeric operand, got Boolean",
        id="sum",
    ),
    pytest.param(
        col("b").sum(),
        SchemaError,
        "sum requires a numeric operand, got Boolean",
        id="row-local-sum",
    ),
    pytest.param(
        col("b").rolling_sum(2).sum(),
        SchemaError,
        "sum requires a numeric operand, got Boolean",
        id="rolling",
    ),
    pytest.param(
        lit(None).shift(1).first(),
        SchemaError,
        "an untyped null needs a dtype to broadcast",
        id="untyped-null",
    ),
    pytest.param(
        col("b").shift(1).cast(Float64).sum(),
        ComputeError,
        "cannot cast Boolean to Float64",
        id="cast",
    ),
    pytest.param(
        (col("b").cast(Float64) + A).sum(),
        ComputeError,
        "cannot cast Boolean to Float64",
        id="cast-left-of-binary",
    ),
    pytest.param(
        (A * col("b").cast(Float64)).max(),
        ComputeError,
        "cannot cast Boolean to Float64",
        id="cast-right-of-binary",
    ),
]


@pytest.mark.parametrize("rows", [0, 3], ids=["empty", "filled"])
@pytest.mark.parametrize("run", [reduced, spread])
@pytest.mark.parametrize(("expr", "error", "message"), INVALID)
def test_invalid_operands_fail_with_and_without_rows(
    expr: Expr,
    error: type[Exception],
    message: str,
    run: Callable[[DataFrame, Expr], object],
    rows: int,
) -> None:
    df = DataFrame(
        {"k": [1] * rows, "a": range(rows), "b": [True] * rows},
        schema={"k": Int64, "a": Int64, "b": Boolean},
    )
    before = frame_snapshot(df)
    with pytest.raises(error, match=f"^{message}$"):
        run(df, expr)
    assert frame_snapshot(df) == before


@pytest.mark.parametrize("rows", [0, 3], ids=["empty", "filled"])
@pytest.mark.parametrize("run", [reduced, spread])
@pytest.mark.parametrize(
    "expr",
    [
        pytest.param(A.sum().over("k").max(), id="direct"),
        pytest.param((A - A.mean().over("k")).sum(), id="binary"),
        pytest.param(A.first().over("k").alias("x").cast(Float64).count(), id="alias-and-cast"),
        pytest.param(A.sum().over("k").shift(1).max(), id="window"),
        pytest.param(A.sum().over("k").sum().sum(), id="nested-reduction"),
        pytest.param((col("missing") + A.sum().over("k")).max(), id="after-a-missing-column"),
    ],
)
def test_nested_over_is_rejected(
    expr: Expr, run: Callable[[DataFrame, Expr], object], rows: int
) -> None:
    df = DataFrame({"k": [1] * rows, "a": range(rows)}, schema={"k": Int64, "a": Int64})
    with pytest.raises(ShapeError, match=NESTED_OVER):
        run(df, expr)


@pytest.mark.parametrize("rows", [0, 3], ids=["empty", "filled"])
@pytest.mark.parametrize(
    "key",
    [
        pytest.param(A.first(), id="aggregate"),
        pytest.param((A + A.sum()).alias("key"), id="nested-aggregate"),
        pytest.param(A.sum().over("k"), id="over"),
    ],
)
def test_over_keys_reject_grouped_expressions(key: Expr, rows: int) -> None:
    df = DataFrame({"k": [1] * rows, "a": range(rows)}, schema={"k": Int64, "a": Int64})
    with pytest.raises(ShapeError, match=GROUPED_KEY):
        df.select(A.len().over("k", key))


def test_over_and_agg_require_their_supported_roots() -> None:
    for expr in (A, A + 1, A.sum() + 1):
        with pytest.raises(
            ShapeError, match="^over requires a root aggregation or window operation$"
        ):
            expr.over("k")
    for expr in (A.cum_sum(), A.shift(1).alias("s"), A.sum() + 1):
        with pytest.raises(ShapeError, match="^expected an aggregate at the root"):
            sample().group_by("k").agg(expr.alias("out"))


def test_failed_validation_precedes_evaluation() -> None:
    df = DataFrame({"k": [1, 1], "a": [INT64_MAX, 1], "b": [True, False]})
    with pytest.raises(SchemaError, match="^sum requires a numeric operand, got Boolean$"):
        df.group_by("k").agg(A.sum(), col("b").sum())
    with pytest.raises(SchemaError, match="^duplicate output name: 'a'$"):
        df.group_by("k").agg(A.cum_sum().max(), A.sum())


LOCAL = {
    "column": A,
    "literal": lit(2),
    "alias": A.alias("z"),
    "arithmetic": (A + 1) * col("b") - A / 2,
    "negation": -A,
    "comparison": A > col("b"),
    "logic": ~((A > 1) & (col("b") < 5) | lit(False)),
    "null-test": A.is_null() | col("b").is_not_null(),
    "fill-null": A.fill_null(7),
    "cast": A.cast(Float64),
}
CROSS_ROW = {
    "sum": A.sum(),
    "mean": A.mean(),
    "min": A.min(),
    "max": A.max(),
    "count": A.count(),
    "len": A.len(),
    "n-unique": A.n_unique(),
    "std": A.std(),
    "var": A.var(),
    "first": A.first(),
    "last": A.last(),
    "cum-sum": A.cum_sum(),
    "cum-min": A.cum_min(),
    "cum-max": A.cum_max(),
    "rolling-sum": A.rolling_sum(2),
    "rolling-mean": A.rolling_mean(2, 1),
    "rolling-min": A.rolling_min(2),
    "rolling-max": A.rolling_max(2, 1),
    "rank": A.rank(),
    "shift": A.shift(1),
    "over": A.sum().over("g"),
}
WRAPPERS = {
    "alias": lambda e: e.alias("z"),
    "negation": operator.neg,
    "null-test": Expr.is_null,
    "fill-null-of-cast": lambda e: e.cast(Float64).fill_null(0.0),
    "left-operand": lambda e: e + A,
    "right-operand": lambda e: A * e,
    "comparison": lambda e: e == 1,
    "negated-logic": lambda e: ~((e > 1) & lit(True)),
    "deep": lambda e: (lit(1) - (-e).alias("z")).cast(Float64).is_not_null(),
}


def depends_only_on_own_row(expr: Expr) -> bool:
    rows = [(4, 3, 0), (4, 1, 0), (None, 2, 0), (9, 8, 0), (1, 5, 0)]
    schema = {"a": Int64, "b": Int64, "g": Int64}

    def values(selected: list[tuple]) -> list[object]:
        data = {name: [row[i] for row in selected] for i, name in enumerate(schema)}
        result = DataFrame(data, schema=schema).select(expr.alias("out"))["out"]
        return [observed(value) for value in result.to_list()]

    return values(rows) == [value for row in rows for value in values([row])]


@pytest.mark.parametrize("expr", [pytest.param(e, id=name) for name, e in LOCAL.items()])
def test_classifier_accepts_row_local_nodes(expr: Expr) -> None:
    assert depends_only_on_own_row(expr)
    assert is_row_local(expr) is True


@pytest.mark.parametrize("expr", [pytest.param(e, id=name) for name, e in CROSS_ROW.items()])
def test_classifier_rejects_nodes_that_read_other_rows(expr: Expr) -> None:
    assert not depends_only_on_own_row(expr)
    assert is_row_local(expr) is False


@pytest.mark.parametrize("wrap", [pytest.param(w, id=name) for name, w in WRAPPERS.items()])
def test_classifier_looks_through_row_local_wrappers(wrap: Callable[[Expr], Expr]) -> None:
    assert is_row_local(wrap(A)) is True
    assert {name for name, expr in CROSS_ROW.items() if is_row_local(wrap(expr))} == set()


def test_classifier_cases_cover_every_syntax_node() -> None:
    kinds = {
        kind
        for kind in vars(syntax).values()
        if isinstance(kind, type) and issubclass(kind, Expr) and kind is not Expr
    }
    cases = (*LOCAL.values(), *CROSS_ROW.values())
    assert {type(node) for expr in cases for node in walk(expr)} == kinds


def test_unknown_nodes_never_take_the_fast_path() -> None:
    class Unknown(Expr):
        __slots__ = ()

    unknown = Unknown()
    for expr in (unknown, unknown.alias("z"), A + unknown, -unknown):
        assert is_row_local(expr) is False
    with pytest.raises(TypeError, match=r"^expected an expression built with col\(\) or lit\(\)$"):
        sample().group_by("k").agg((A + unknown).sum())


SCHEMA = {
    "f": Float64,
    "s": String,
    "a": Int64,
    "x": Float64,
    "p": Boolean,
    "t": Categorical,
}
AGGREGATES = ("sum", "mean", "min", "max", "count", "len", "n_unique", "std", "var", "first")
NONNUMERIC = ("count", "len", "n_unique", "first", "last")
type Record = tuple[CellValue, ...]


@dataclass(frozen=True, eq=False)
class Case:
    rows: list[Record]
    keys: tuple[str, ...]
    expr: Expr


@st.composite
def local_numbers(draw: st.DrawFn, dtype: DType, depth: int = 2) -> Expr:
    literal = st.integers(-3, 3) if dtype is Int64 else st.sampled_from([0.0, -0.0, 0.5, -2.0])
    if depth == 0:
        name = "a" if dtype is Int64 else "x"
        return draw(st.one_of(st.just(col(name)), st.just(col(name)), literal.map(lit)))
    child = local_numbers(dtype, depth - 1)
    kinds = ["leaf", "binary", "negate", "fill", "convert"]
    if dtype is Float64:
        kinds.append("divide")
    match draw(st.sampled_from(kinds)):
        case "leaf":
            return draw(child)
        case "binary":
            apply = draw(st.sampled_from([operator.add, operator.sub, operator.mul]))
            return apply(draw(child), draw(child))
        case "negate":
            return -draw(child)
        case "fill":
            return draw(child).fill_null(draw(literal))
        case "divide":
            return draw(child) / draw(child)
        case _ if dtype is Int64:
            return draw(local_flags(depth - 1)).cast(Int64)
        case _:
            return draw(local_numbers(Int64, depth - 1)).cast(Float64)


@st.composite
def local_flags(draw: st.DrawFn, depth: int = 2) -> Expr:
    if depth == 0:
        return draw(st.sampled_from([col("p"), col("x").is_null(), col("t") == "a"]))
    child = local_flags(depth - 1)
    match draw(st.sampled_from(["compare", "and", "or", "not", "null"])):
        case "compare":
            apply = draw(st.sampled_from([operator.eq, operator.lt, operator.ge]))
            dtype = draw(st.sampled_from([Int64, Float64]))
            numbers = local_numbers(dtype, depth - 1)
            return apply(draw(numbers), draw(numbers))
        case "and":
            return draw(child) & draw(child)
        case "or":
            return draw(child) | draw(child)
        case "not":
            return ~draw(child)
        case _:
            return draw(child).is_null()


@st.composite
def window_of(draw: st.DrawFn, operand: Expr) -> Expr:
    match draw(st.sampled_from(["shift", "cumulative", "rolling", "rank"])):
        case "shift":
            return operand.shift(draw(st.sampled_from([-2, -1, 1, 2])))
        case "cumulative":
            return getattr(operand, "cum_" + draw(st.sampled_from(["sum", "min", "max"])))()
        case "rolling":
            size = draw(st.integers(2, 4))
            op = draw(st.sampled_from(["sum", "mean", "min", "max"]))
            return getattr(operand, "rolling_" + op)(size, draw(st.integers(0, size)))
        case _:
            method = draw(st.sampled_from(get_args(RankMethod.__value__)))
            return operand.rank(method, draw(st.booleans()))


@st.composite
def cross_row_numbers(draw: st.DrawFn) -> Expr:
    dtype = draw(st.sampled_from([Int64, Float64]))
    operand = draw(local_numbers(dtype, 1))
    reduction = getattr(operand, draw(st.sampled_from(("sum", "mean", "max", "count", "last"))))()
    window = draw(window_of(operand))
    return draw(
        st.sampled_from(
            [
                reduction,
                window,
                operand - reduction,
                operand / reduction,
                (window * 2).alias("inner"),
                window - window.mean(),
                reduction.shift(1),
                window.cast(Float64).fill_null(0.5),
                (window > reduction).cast(Int64),
                draw(window_of(window)),
            ]
        )
    )


@st.composite
def aggregates(draw: st.DrawFn, *, local: bool) -> Expr:
    if draw(st.integers(0, 4)) == 0:
        operand = draw(st.sampled_from([col("t"), col("p")]) | local_flags())
        if not local:
            operand = operand.shift(draw(st.sampled_from([-1, 1])))
        return getattr(operand, draw(st.sampled_from(NONNUMERIC)))()
    numbers = st.one_of(local_numbers(Int64), local_numbers(Float64))
    operand = draw(numbers if local else cross_row_numbers())
    return getattr(operand, draw(st.sampled_from((*AGGREGATES, "last"))))()


@st.composite
def cases(draw: st.DrawFn, *, local: bool) -> Case:
    key = st.tuples(st.sampled_from([None, nan, 0.0, 2.5]), st.sampled_from([None, "", "猫"]))
    pool = draw(st.lists(key, min_size=2, max_size=4, unique_by=key_token))
    extra = draw(st.lists(st.sampled_from(pool), max_size=8))
    keys = [
        (draw(st.sampled_from([0.0, -0.0])) if f == 0.0 else f, s)
        for f, s in draw(st.permutations([*pool, *pool[:2], *extra]))
    ]
    values = st.tuples(
        st.none() | st.integers(-8, 8),
        st.none() | st.sampled_from([nan, inf, -inf, 0.0, -0.0, 0.25, -1.5, 3.0]),
        st.none() | st.booleans(),
        st.none() | st.sampled_from(["", "a", "я"]),
    )
    rows: list[Record] = [(*k, *draw(values)) for k in keys]
    names = draw(st.sampled_from([("f",), ("s",), ("f", "s"), ("s", "f")]))
    return Case(rows, names, draw(aggregates(local=local)))


def frame_of(rows: list[Record]) -> DataFrame:
    data = {name: [row[i] for row in rows] for i, name in enumerate(SCHEMA)}
    return DataFrame(data, schema=SCHEMA)


def reference_groups(case: Case) -> list[list[int]]:
    positions = [list(SCHEMA).index(name) for name in case.keys]
    groups: dict[tuple[object, ...], list[int]] = {}
    for i, row in enumerate(case.rows):
        groups.setdefault(key_token(tuple(row[p] for p in positions)), []).append(i)
    return list(groups.values())


@pytest.mark.parametrize("local", [True, False], ids=["row-local", "cross-row"])
@settings(deadline=None)
@given(data=st.data())
def test_evaluation_contexts_agree(local: bool, data: st.DataObject) -> None:
    case = data.draw(cases(local=local))
    df = frame_of(case.rows)
    before = frame_snapshot(df)
    expr = case.expr.alias("out")
    groups = reference_groups(case)
    contexts = [frame_of([case.rows[i] for i in rows]).select(expr) for rows in groups]
    expected = [observed(context["out"][0]) for context in contexts]

    result = df.group_by(*case.keys).agg(expr)
    assert list(result.schema.items()) == [
        *((name, SCHEMA[name]) for name in case.keys),
        ("out", contexts[0].schema["out"]),
    ]
    assert [observed(value) for value in result["out"].to_list()] == expected
    for name in case.keys:
        representatives = [df[name][rows[0]] for rows in groups]
        assert list(map(observed, result[name].to_list())) == list(map(observed, representatives))

    windowed = df.select(expr.over(*case.keys))
    assert windowed.schema == contexts[0].schema
    by_row = {i: value for rows, value in zip(groups, expected, strict=True) for i in rows}
    assert [observed(value) for value in windowed["out"].to_list()] == [
        by_row[i] for i in range(df.height)
    ]
    assert frame_snapshot(df) == before


@settings(deadline=None)
@given(cases(local=True))
def test_fast_and_general_paths_agree(case: Case) -> None:
    df = frame_of(case.rows)
    columns = {name: column_of(df[name]) for name in df.columns}
    groups = reference_groups(case)
    group_ids = {i: g for g, rows in enumerate(groups) for i in rows}
    partition = Partition(tuple(group_ids[i] for i in range(df.height)), tuple(map(tuple, groups)))
    root = root_aggregation(case.expr)
    assert root is not None
    paths = [
        route({"out": root}, columns, partition)["out"]
        for route in (evaluate_grouped, _reduce_within_groups)
    ]
    fast, general = paths
    assert fast.dtype is general.dtype
    assert list(map(observed, fast.to_list())) == list(map(observed, general.to_list()))


def test_row_local_operands_never_gather_groups(monkeypatch: pytest.MonkeyPatch) -> None:
    gathered: list[int] = []
    take = Column.take

    def trace(column: Column, indices: tuple[int, ...]) -> Column:
        gathered.append(len(indices))
        return take(column, indices)

    df = DataFrame({"k": [i % 5 for i in range(40)], "a": range(40)})
    monkeypatch.setattr(Column, "take", trace)
    df.group_by("k").agg((A * 2).sum(), A.max().alias("max"))
    assert gathered == [5]
    gathered.clear()
    df.select((A * 2).sum().over("k"))
    assert gathered == [40]


def test_one_partition_serves_every_aggregate(monkeypatch: pytest.MonkeyPatch) -> None:
    heights: list[int] = []
    build = Partition.from_keys

    def trace(cls: type[Partition], keys: tuple[Column, ...], height: int) -> Partition:
        heights.append(height)
        return build(keys, height)

    monkeypatch.setattr(Partition, "from_keys", classmethod(trace))
    sample().group_by("k").agg(A.sum(), A.cum_sum().max().alias("b"), A.rank().max().alias("c"))
    assert heights == [4]


type Pair = tuple[Expr, pl.Expr]
P = pl.col("a")
PAIRS: dict[str, Pair] = {
    "nested-mean": ((A - A.mean()).sum(), (P - P.mean()).sum()),
    "nested-extremes": ((A.max() - A.min()).max(), (P.max() - P.min()).max()),
    "cum-sum": (A.cum_sum().max(), P.cum_sum().max()),
    "cum-min": (A.cum_min().last(), P.cum_min().last()),
    "shift-forward": (A.shift(1).sum(), P.shift(1).sum()),
    "shift-backward": (A.shift(-2).first(), P.shift(-2).first()),
    "rolling-sum": (A.rolling_sum(2, 1).max(), P.rolling_sum(2, min_samples=1).max()),
    "rolling-mean": (A.rolling_mean(3, 2).sum(), P.rolling_mean(3, min_samples=2).sum()),
    "average-rank": (A.rank().max(), P.rank().max()),
    "dense-rank": (A.rank("dense").max(), P.rank("dense").max().cast(pl.Int64)),
    "stacked": (A.shift(1).cum_sum().last(), P.shift(1).cum_sum().last()),
}
POLARS_DTYPES = {Int64: pl.Int64, Float64: pl.Float64, String: pl.String}


def matches_polars(actual: DataFrame, expected: pl.DataFrame) -> None:
    assert {n: POLARS_DTYPES[t] for n, t in actual.schema.items()} == dict(expected.schema)
    assert actual.columns == expected.columns
    for name, dtype in actual.schema.items():
        values = list(zip(actual[name].to_list(), expected[name].to_list(), strict=True))
        if dtype is not Float64:
            assert [a for a, _ in values] == [b for _, b in values]
            continue
        for a, b in values:
            if a == b == 0:
                assert result_value(a) == result_value(b)
            elif result_value(a) != result_value(b):
                assert isinstance(a, float) and isinstance(b, float)
                assert isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


@pytest.mark.parametrize("pair", [pytest.param(pair, id=name) for name, pair in PAIRS.items()])
@settings(
    deadline=None,
    max_examples=min(40, settings.get_profile(settings.get_current_profile_name()).max_examples),
)
@given(
    rows=st.lists(
        st.tuples(
            st.sampled_from([None, "x", "y"]),
            st.sampled_from([None, 1]),
            st.none() | st.integers(-9, 9),
        ),
        max_size=14,
    ),
    keys=st.sampled_from([("k",), ("k", "j")]),
)
def test_grouped_expressions_match_polars(
    pair: Pair, rows: list[tuple[str | None, int | None, int | None]], keys: tuple[str, ...]
) -> None:
    data = {name: [row[i] for row in rows] for i, name in enumerate(("k", "j", "a"))}
    df = DataFrame(data, schema={"k": String, "j": Int64, "a": Int64})
    oracle = pl.DataFrame(data, schema={"k": pl.String, "j": pl.Int64, "a": pl.Int64})
    expr, reference = pair
    matches_polars(
        df.group_by(*keys).agg(expr.alias("out")),
        oracle.group_by(*keys, maintain_order=True).agg(reference.alias("out")),
    )
    matches_polars(
        df.select(expr.over(*keys).alias("out")),
        oracle.select(reference.over(*keys).alias("out")),
    )


@pytest.mark.parametrize(
    ("expr", "reference", "ours", "theirs"),
    [
        pytest.param(A.sum().sum(), P.sum().sum(), [6, 60], [3, 30], id="nested-sum"),
        pytest.param(A.sum().len(), P.sum().len(), [2, 2], [1, 1], id="nested-len"),
        pytest.param(lit(5).sum(), pl.lit(5).sum(), [10, 10], [5, 5], id="literal-sum"),
        pytest.param(lit(1).len(), pl.lit(1).len(), [2, 2], [1, 1], id="literal-len"),
    ],
)
def test_scalar_broadcast_deviates_from_polars(
    expr: Expr, reference: pl.Expr, ours: list[int], theirs: list[int]
) -> None:
    df = sample()
    oracle = pl.DataFrame({name: df[name].to_list() for name in df.columns})
    grouped = oracle.group_by("k", maintain_order=True).agg(reference.alias("out"))
    assert reduced(df, expr) == ours
    assert grouped["out"].to_list() == theirs


def test_selected_reduction_repeats_on_every_row_unlike_polars() -> None:
    df = sample()
    oracle = pl.DataFrame({name: df[name].to_list() for name in df.columns})
    assert df.select(A.sum())["a"].to_list() == [33] * 4
    assert oracle.select(P.sum())["a"].to_list() == [33]


def test_invalid_group_schemas_do_not_access_operands(monkeypatch: pytest.MonkeyPatch) -> None:
    df = sample()
    partition = Partition.from_keys([column_of(df["k"])], df.height)
    good, bad = root_aggregation((A + 1).sum()), root_aggregation(col("k").rolling_mean(2).max())
    assert good is not None and bad is not None

    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail("aggregate data accessed before schema rejection")

    with monkeypatch.context() as patch:
        for method in ("get", "take", "numeric_storage", "int64_storage", "boolean_storage"):
            patch.setattr(Column, method, unexpected)
        for method in ("evaluate_expr", "_gather_group", "reduce_groups", "broadcast_scalar"):
            patch.setattr(evaluation, method, unexpected)
        assert_fails(
            lambda: evaluate_grouped({"good": good, "bad": bad}, df._columns, partition),
            SchemaError,
            "mean requires a numeric operand, got String",
        )
