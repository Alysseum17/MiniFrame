from collections.abc import Callable
from math import inf, nan
from typing import Any

import pytest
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
    SchemaError,
    ShapeError,
    String,
    col,
    lit,
)
from miniframe.dtype import INT64_MAX, INT64_MIN
from miniframe.expr import Binary, LiteralExpr, with_children
from miniframe.lazy import optimizer, plan
from miniframe.lazy.explain import format_expr
from miniframe.lazy.optimizer import fold_constants, optimize_plan
from miniframe.lazy.schema import result_dtype

type Frame = Any
type Pipeline = Callable[[Frame], Frame]

SCHEMA = {"a": Int64, "f": Float64, "b": Boolean, "c": Boolean, "s": String, "t": Categorical}
DATA: dict[str, list[CellValue]] = {
    "a": [5, None, -3, 8, 0, INT64_MAX, 2],
    "f": [0.5, nan, None, -0.0, inf, -1.0, 3.0],
    "b": [True, False, None, True, True, None, False],
    "c": [True, True, True, None, False, None, None],
    "s": ["x", "y", "x", None, "", "z", "x"],
    "t": ["x", "w", None, "x", "q", "z", ""],
}
DF = DataFrame(DATA, schema=SCHEMA)
OVERFLOW = lit(INT64_MAX) + 1
UNTYPED = lit(None)


def contents(df: DataFrame) -> tuple[object, ...]:
    rows = [tuple(map(scalar_bits, row)) for row in df.rows()]
    return df.shape, list(df.schema.items()), rows


def optimized(query: Frame) -> str:
    return query.explain(optimize=True)


def assert_agreement(build: Pipeline, df: DataFrame = DF) -> None:
    before = frame_snapshot(df)
    expected = contents(build(df))
    query = build(df.lazy())
    for optimize in (True, False, True):
        assert contents(query.collect(optimize=optimize)) == expected
    assert frame_snapshot(df) == before


@pytest.mark.parametrize(
    ("expr", "text", "dtype", "value"),
    [
        pytest.param(lit(2) + lit(3), "lit(5)", Int64, 5, id="add"),
        pytest.param(
            (lit(2) - 5) * (lit(1) + lit(1)), "lit(-6)", Int64, -6, id="nested-arithmetic"
        ),
        pytest.param(lit(INT64_MAX) - 1 + 1, f"lit({INT64_MAX})", Int64, INT64_MAX, id="exact-int"),
        pytest.param(lit(0.5) + 1, "lit(1.5)", Float64, 1.5, id="mixed"),
        pytest.param(lit(1) / lit(2), "lit(0.5)", Float64, 0.5, id="divide"),
        pytest.param(lit(1) / lit(0), "lit(float('inf'))", Float64, inf, id="infinity"),
        pytest.param(
            lit(1) / lit(-0.0), "lit(float('-inf'))", Float64, -inf, id="negative-infinity"
        ),
        pytest.param(lit(0) / lit(0), "lit(float('nan'))", Float64, nan, id="nan"),
        pytest.param(-lit(0.0), "lit(-0.0)", Float64, -0.0, id="negative-zero"),
        pytest.param(lit(-0.0) + 0.0, "lit(0.0)", Float64, 0.0, id="positive-zero"),
        pytest.param(lit(2) < lit(2.5), "lit(True)", Boolean, True, id="numeric-comparison"),
        pytest.param(lit("a") == lit("b"), "lit(False)", Boolean, False, id="text-comparison"),
        pytest.param(lit(nan) == lit(nan), "lit(False)", Boolean, False, id="nan-comparison"),
        pytest.param(
            UNTYPED == UNTYPED, "lit(None).cast(Boolean)", Boolean, None, id="null-comparison"
        ),
        pytest.param(lit(False) & UNTYPED, "lit(False)", Boolean, False, id="kleene-and"),
        pytest.param(
            lit(True) & UNTYPED, "lit(None).cast(Boolean)", Boolean, None, id="kleene-and-null"
        ),
        pytest.param(lit(True) | UNTYPED, "lit(True)", Boolean, True, id="kleene-or"),
        pytest.param(~UNTYPED, "lit(None).cast(Boolean)", Boolean, None, id="kleene-not"),
        pytest.param(UNTYPED.is_null(), "lit(True)", Boolean, True, id="is-null"),
        pytest.param(lit(1).is_not_null(), "lit(True)", Boolean, True, id="is-not-null"),
        pytest.param(UNTYPED.cast(Int64), "lit(None).cast(Int64)", Int64, None, id="typed-null"),
        pytest.param(
            UNTYPED.cast(Float64), "lit(None).cast(Float64)", Float64, None, id="typed-float-null"
        ),
        pytest.param(
            UNTYPED.cast(Int64) + 1, "lit(None).cast(Int64)", Int64, None, id="null-arithmetic"
        ),
        pytest.param(
            UNTYPED.cast(Int64) / 1, "lit(None).cast(Float64)", Float64, None, id="null-division"
        ),
        pytest.param(lit("12").cast(Int64), "lit(12)", Int64, 12, id="cast"),
        pytest.param(lit(2).cast(Float64), "lit(2.0)", Float64, 2.0, id="cast-float"),
        pytest.param(
            lit("x").cast(Categorical),
            "lit('x').cast(Categorical)",
            Categorical,
            "x",
            id="category",
        ),
        pytest.param(UNTYPED.fill_null(7), "lit(7)", Int64, 7, id="fill-untyped"),
        pytest.param(UNTYPED.cast(Float64).fill_null(0.5), "lit(0.5)", Float64, 0.5, id="fill"),
        pytest.param(
            UNTYPED.cast(Categorical).fill_null("x"),
            "lit('x').cast(Categorical)",
            Categorical,
            "x",
            id="fill-category",
        ),
        pytest.param(lit(2).alias("x") + lit(3).alias("y"), "lit(5)", Int64, 5, id="inner-aliases"),
    ],
)
def test_constants_fold_to_typed_literals(
    expr: Expr, text: str, dtype: DType, value: CellValue
) -> None:
    folded = fold_constants(expr)
    assert isinstance(folded, LiteralExpr)
    assert folded.scalar.dtype is dtype
    assert scalar_bits(folded.scalar.value) == scalar_bits(value)
    assert format_expr(folded) == text
    assert fold_constants(folded) is folded
    for df in (DF, DF.head(0)):
        query = df.lazy().select(expr)
        assert optimized(query).splitlines()[0] == f"SELECT [{text}]"
        result = query.collect()
        assert result.schema == {"literal": dtype}
        expected = [scalar_bits(value)] * df.height
        assert list(map(scalar_bits, result["literal"].to_list())) == expected
        assert_agreement(lambda frame: frame.select(expr), df)


@pytest.mark.parametrize(
    ("expr", "text", "name"),
    [
        (col("a") / (lit(2) + lit(3)), "(col('a') / lit(5))", "a"),
        (
            (lit(2) * 3) / (col("f") / (col("a") / -lit(1))),
            "(lit(6) / (col('f') / (col('a') / lit(-1))))",
            "f",
        ),
        ((lit(2) + 3).alias("answer"), "lit(5).alias('answer')", "answer"),
        ((lit(2) + 3).alias("inner").alias(""), "lit(5).alias('inner').alias('')", ""),
        ((lit(2) + 3).alias("x") * 2, "lit(10)", "literal"),
        (col("a").count() / (lit(2) * lit(3)), "(col('a').count() / lit(6))", "a"),
        (col("f").fill_null(0.0) + (lit(1) + 1), "(col('f').fill_null(0.0) + lit(2))", "f"),
        (col("a").is_null() | (lit(1) > 2), "(col('a').is_null() | lit(False))", "a"),
        ((lit(2) + 3).sum(), "lit(5).sum()", "literal"),
        ((lit(2) + 3).cum_sum(), "lit(5).cum_sum()", "literal"),
        ((lit(2) + 3).rolling_sum(2, 1), "lit(5).rolling_sum(2, 1)", "literal"),
        ((lit(2) + 3).rank("dense", True), "lit(5).rank('dense', True)", "literal"),
        ((lit(2) + 3).shift(-1), "lit(5).shift(-1)", "literal"),
        (
            (lit(2) + 3).sum().over(col("b"), lit(1) + 1).alias("w"),
            "lit(5).sum().over(col('b'), lit(2)).alias('w')",
            "w",
        ),
        ((lit(2) + 3).shift(1).over("s"), "lit(5).shift(1).over(col('s'))", "s"),
    ],
)
def test_constant_operands_fold_inside_other_expressions(expr: Expr, text: str, name: str) -> None:
    folded = fold_constants(expr)
    assert format_expr(folded) == text
    assert fold_constants(folded) is folded
    assert DF.lazy().select(expr).collect().columns == [name]
    for df in (DF, DF.head(0)):
        assert_agreement(lambda frame: frame.select(expr), df)


@pytest.mark.parametrize(
    "expr",
    [
        col("a"),
        col("a") / 2,
        lit(2),
        lit(2).alias("x"),
        UNTYPED,
        lit(2).sum(),
        lit(2).len(),
        lit(2).sum() + 1,
        lit(2).first() / lit(2).count(),
        lit(2).cum_sum(),
        lit(2).cum_max() + 1,
        lit(2).rolling_mean(2, 1),
        lit(2).rank(),
        lit(2).shift(1),
        lit(2).sum().over("s"),
        lit(2).cum_sum().over(lit(1)),
    ],
)
def test_context_dependent_expressions_are_unchanged(expr: Expr) -> None:
    assert fold_constants(expr) is expr
    for df in (DF, DF.head(0)):
        query = df.lazy().with_columns(expr.alias("new"))
        if expr is not UNTYPED:
            assert_agreement(lambda frame: frame.with_columns(expr.alias("new")), df)
        assert optimize_plan(query._plan) is query._plan


def test_constants_fold_in_every_expression_field() -> None:
    two = lit(1) + lit(1)

    def build(frame: Frame) -> Frame:
        return (
            frame.filter(col("f") < two)
            .with_columns((col("f") * two).alias("g"))
            .sort(["s", col("f") * two], descending=[False, True])
            .group_by("s", (col("a") / two).alias("k"))
            .agg((col("g") / two).sum().alias("total"))
            .select("s", col("total") - two)
        )

    expected = """\
SELECT ['s', (col('total') - lit(2))]
  GROUP_BY ['s', (col('a') / lit(2)).alias('k')] AGG [(col('g') / lit(2)).sum().alias('total')]
    SORT ['s', (col('f') * lit(2))] descending=[False, True], nulls_last=False
      WITH_COLUMNS [(col('f') * lit(2)).alias('g')]
        FILTER [(col('f') < lit(2))]
          SELECT ['a', 'f', 's']
            SOURCE ["""
    assert optimized(build(DF.lazy())).startswith(expected)
    assert_agreement(build)


def test_both_inputs_of_binary_plans_are_optimized() -> None:
    def side(frame: Frame) -> Frame:
        return frame.select("s", (lit(1) + 1).alias("n"))

    query = side(DF.lazy()).join(side(DF.lazy()), on="s").vstack(side(DF.lazy()).join(DF, on="s"))
    assert optimized(query).count("lit(2)") == 3
    assert "lit(1)" not in optimized(query)
    assert_agreement(
        lambda frame: (
            side(frame).join(side(frame), on="s").vstack(side(frame).join(side(frame), on="s"))
        )
    )


INVALID_CONSTANTS: list[Any] = [
    (OVERFLOW, ComputeError),
    (-lit(INT64_MIN), ComputeError),
    (lit("x").cast(Int64), ComputeError),
    (lit(1.5).cast(Int64), ComputeError),
    (lit(True).cast(Float64), ComputeError),
    (lit(1) & lit(True), SchemaError),
    (~lit(1), SchemaError),
    (lit("x") + 1, SchemaError),
    (lit("x") < 1, SchemaError),
    (lit(1).fill_null("x"), SchemaError),
    (UNTYPED + UNTYPED, SchemaError),
    (-UNTYPED, SchemaError),
    (UNTYPED, SchemaError),
    (UNTYPED.alias("n"), SchemaError),
]


def assert_same_failure(build: Pipeline, error: type[Exception], df: DataFrame = DF) -> None:
    with pytest.raises(error) as expected:
        build(df)
    query = build(df.lazy())
    description = query.explain(optimize=True)
    for optimize in (True, False, True):
        with pytest.raises(error) as caught:
            query.collect(optimize=optimize)
        assert type(caught.value) is type(expected.value)
        assert str(caught.value) == str(expected.value)
    assert query.explain(optimize=True) == description


@pytest.mark.parametrize(("expr", "error"), INVALID_CONSTANTS)
def test_failing_constants_stay_in_place(expr: Expr, error: type[Exception]) -> None:
    assert fold_constants(expr) is expr
    for df in (DF, DF.head(0)):
        assert_same_failure(lambda frame: frame.select(expr), error, df)
        assert_same_failure(lambda frame: frame.filter(expr), error, df)


def test_constants_next_to_failing_ones_still_fold() -> None:
    expr = (lit(1) + 2) * OVERFLOW
    assert format_expr(fold_constants(expr)) == f"(lit(3) * (lit({INT64_MAX}) + lit(1)))"
    assert_same_failure(lambda frame: frame.select(expr), ComputeError)


def test_unexpected_evaluation_errors_are_not_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    failure = AssertionError("simulated defect")

    def fail(*args: object, **kwargs: object) -> None:
        raise failure

    query = DF.lazy().select(lit(1) + 1)
    with monkeypatch.context() as patch:
        patch.setattr("miniframe.lazy.optimizer.evaluate_expr", fail)
        assert "lit(1)" in query.explain(optimize=False)
        with pytest.raises(AssertionError) as caught:
            query.explain(optimize=True)
    assert caught.value is failure


def test_each_constant_node_is_evaluated_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0
    evaluate = optimizer.evaluate_expr

    def count(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        return evaluate(*args, **kwargs)

    monkeypatch.setattr(optimizer, "evaluate_expr", count)
    expr: Expr = lit(0)
    for _ in range(50):
        expr = expr + 1
    assert format_expr(fold_constants(expr)) == "lit(50)"
    assert calls == 50


def filters(query: Frame) -> int:
    return optimized(query).count("FILTER")


A, B = col("a"), col("b")
SAFE_PAIRS: list[Any] = [
    pytest.param(A > 0, A < 6, "((col('a') > lit(0)) & (col('a') < lit(6)))", [0, 6], id="numeric"),
    pytest.param(
        A >= 0.5,
        col("f") > A,
        "((col('a') >= lit(0.5)) & (col('f') > col('a')))",
        [6],
        id="mixed-numeric-columns",
    ),
    pytest.param(
        A != 5,
        col("f") <= 3,
        "((col('a') != lit(5)) & (col('f') <= lit(3)))",
        [3, 5, 6],
        id="numeric-null",
    ),
    pytest.param(B, col("c"), "(col('b') & col('c'))", [0], id="boolean-columns"),
    pytest.param(col("c"), B, "(col('c') & col('b'))", [0], id="boolean-columns-reversed"),
    pytest.param(
        ~B,
        col("c").is_null(),
        "((~col('b')) & col('c').is_null())",
        [6],
        id="not-and-null-check",
    ),
    pytest.param(
        A.is_not_null(),
        col("s").is_not_null(),
        "(col('a').is_not_null() & col('s').is_not_null())",
        [0, 2, 4, 5, 6],
        id="null-checks",
    ),
    pytest.param(
        col("s") == "x",
        col("t") <= "x",
        "((col('s') == lit('x')) & (col('t') <= lit('x')))",
        [0, 6],
        id="text",
    ),
    pytest.param(
        col("s") == col("t"),
        col("t") != "z",
        "((col('s') == col('t')) & (col('t') != lit('z')))",
        [0],
        id="string-categorical",
    ),
    pytest.param(
        B >= False,
        col("c") == True,  # noqa: E712
        "((col('b') >= lit(False)) & (col('c') == lit(True)))",
        [0, 1],
        id="boolean-comparison",
    ),
    pytest.param(
        (B | col("c")).alias("x"),
        ~(A < 0),
        "((col('b') | col('c')).alias('x') & (~(col('a') < lit(0))))",
        [0, 3, 4],
        id="compound",
    ),
    pytest.param(lit(True), B, "(lit(True) & col('b'))", [0, 3, 4], id="literal-true"),
    pytest.param(B, lit(False), "(col('b') & lit(False))", [], id="literal-false"),
    pytest.param(
        UNTYPED.cast(Boolean),
        B,
        "(lit(None).cast(Boolean) & col('b'))",
        [],
        id="typed-null",
    ),
    pytest.param(
        A > UNTYPED.cast(Int64),
        B,
        "((col('a') > lit(None).cast(Int64)) & col('b'))",
        [],
        id="typed-null-comparison",
    ),
    pytest.param(
        A.is_null(),
        A.is_not_null(),
        "(col('a').is_null() & col('a').is_not_null())",
        [],
        id="no-rows",
    ),
    pytest.param(
        A.is_null() | A.is_not_null(),
        lit(True),
        "((col('a').is_null() | col('a').is_not_null()) & lit(True))",
        list(range(7)),
        id="all-rows",
    ),
    pytest.param(
        A > (lit(1) + lit(1)),
        B & (lit("1").cast(Int64) == 1),
        "((col('a') > lit(2)) & (col('b') & lit(True)))",
        [0, 3],
        id="after-folding",
    ),
]


@pytest.mark.parametrize(("first", "second", "predicate", "rows"), SAFE_PAIRS)
def test_safe_filters_are_combined(
    first: Expr, second: Expr, predicate: str, rows: list[int]
) -> None:
    query = DF.lazy().filter(first).filter(second)
    merged = optimize_plan(query._plan)
    assert isinstance(merged, plan.Filter)
    assert isinstance(merged.child, plan.Source)
    assert merged.child.frame is DF
    assert format_expr(merged.predicate) == predicate
    expected = [DF.rows()[i] for i in rows]
    result = query.collect()
    assert result.schema == SCHEMA
    assert [tuple(map(scalar_bits, row)) for row in result.rows()] == [
        tuple(map(scalar_bits, row)) for row in expected
    ]
    for df in (DF, DF.head(0)):
        assert_agreement(lambda frame: frame.filter(first).filter(second), df)
    assert filters(query) == 1
    assert query.explain(optimize=False).count("FILTER") == 2


def test_kleene_truth_table_is_preserved() -> None:
    outcomes: list[CellValue] = [True, False, None]
    p: list[CellValue] = [x for x in outcomes for _ in outcomes]
    q: list[CellValue] = outcomes * 3
    df = DataFrame({"p": p, "q": q, "row": range(9)}, schema={"p": Boolean, "q": Boolean})
    query = df.lazy().filter(col("p")).filter(col("q"))
    assert filters(query) == 1
    assert query.collect().rows() == [(True, True, 0)]


def test_collect_runs_the_optimized_plan_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Default collect executes the merged filter once; optimize=False runs both as built."""
    eager_filter = DataFrame.filter
    calls: list[Expr] = []

    def counted(frame: DataFrame, predicate: Expr) -> DataFrame:
        calls.append(predicate)
        return eager_filter(frame, predicate)

    monkeypatch.setattr(DataFrame, "filter", counted)
    query = DataFrame({"a": [1, 2, 3]}).lazy().filter(col("a") > 1).filter(col("a") < 3)
    counts = []
    for run in (query.collect, lambda: query.collect(optimize=False)):
        calls.clear()
        assert run().rows() == [(2,)]
        counts.append(len(calls))
    assert counts == [1, 2]


def test_chains_combine_in_order() -> None:
    def build(frame: Frame) -> Frame:
        return frame.filter(A > -5).filter(B).filter(A < 100).filter(col("f") < 2.0)

    query = build(DF.lazy())
    assert optimized(query).splitlines()[0] == (
        "FILTER [((((col('a') > lit(-5)) & col('b')) & (col('a') < lit(100)))"
        " & (col('f') < lit(2.0)))]"
    )
    assert filters(query) == 1
    assert_agreement(build)
    once = optimize_plan(query._plan)
    assert optimize_plan(once) is once


def test_combined_literals_fold_and_stay_stable() -> None:
    query = DF.lazy().filter(lit(True)).filter(lit(False))
    once = optimize_plan(query._plan)
    assert optimized(query).startswith("FILTER [lit(False)]\n  SOURCE")
    assert optimize_plan(once) is once


SCHEMA_PRESERVING: list[Any] = [
    pytest.param(lambda f: f.sort("a"), id="sort"),
    pytest.param(lambda f: f.head(6).tail(5), id="head-and-tail"),
    pytest.param(lambda f: f.unique(["s"]), id="unique"),
    pytest.param(lambda f: f.drop_nulls(["a"]), id="drop-nulls"),
    pytest.param(lambda f: f.vstack(DF), id="vstack"),
    pytest.param(lambda f: f.filter(A.cum_max() > 0), id="window-filter"),
]


@pytest.mark.parametrize("prepare", SCHEMA_PRESERVING)
def test_known_schemas_pass_through_preserving_nodes(prepare: Pipeline) -> None:
    def build(frame: Frame) -> Frame:
        return prepare(frame).filter(B).filter(A > 0)

    original = build(DF.lazy())
    assert original.explain(optimize=False).count("FILTER") - filters(original) == 1
    assert_agreement(build)


def test_filters_separated_by_other_nodes_are_not_combined() -> None:
    query = DF.lazy().filter(B).sort("a").filter(A > 0).head(3).filter(col("c"))
    assert optimize_plan(query._plan) is query._plan


UNSAFE_PAIRS: list[Any] = [
    pytest.param(A.is_not_null(), A + 0 > 0, id="arithmetic-after"),
    pytest.param(A < 10, A + 1 > 0, id="overflow-on-discarded-row"),
    pytest.param(A * 1 > 0, A < 10, id="arithmetic-before"),
    pytest.param(col("s") == "1", col("s").cast(Int64) > 0, id="cast"),
    pytest.param(A < 10, -A < 10, id="negation"),
    pytest.param(A > 0, col("b").fill_null(False), id="fill"),
    pytest.param(A > 0, A > A.mean(), id="aggregate"),
    pytest.param(A < 10, A.cum_sum() > 5, id="cumulative"),
    pytest.param(A > 0, A.rolling_max(2, 1) > 5, id="rolling"),
    pytest.param(A > 0, A.rank() > 1.0, id="rank"),
    pytest.param(A > 0, A.shift(1).is_null(), id="shift"),
    pytest.param(A > 0, A == A.max().over("s"), id="partitioned-aggregate"),
    pytest.param(A > 0, A.cum_max().over("s") > 2, id="partitioned-window"),
    pytest.param(A.cum_max() > 5, A > 0, id="window-first"),
]


@pytest.mark.parametrize(("first", "second"), UNSAFE_PAIRS)
def test_unsafe_filters_stay_separate(first: Expr, second: Expr) -> None:
    query = DF.lazy().filter(first).filter(second)
    assert optimize_plan(query._plan) is query._plan
    for df in (DF, DF.head(0)):
        assert_agreement(lambda frame: frame.filter(first).filter(second), df)


def test_merging_unsafe_filters_would_fail() -> None:
    text = DataFrame({"a": ["1", "invalid"]})
    casts = text.lazy().filter(col("a") != "invalid").filter(col("a").cast(Int64) > 0)
    assert casts.collect().rows() == [("1",)]
    with pytest.raises(
        ComputeError, match="^String to Int64 at position 1: expected a decimal integer$"
    ):
        text.filter((col("a") != "invalid") & (col("a").cast(Int64) > 0))
    sums = DF.lazy().filter(A < 10).filter((A + 1) > 0)
    assert sums.collect()["a"].to_list() == [5, 8, 0, 2]
    with pytest.raises(ComputeError, match="^Int64 overflow$"):
        DF.filter((A < 10) & ((A + 1) > 0))


def test_unsafe_predicate_splits_a_chain() -> None:
    query = DF.lazy().filter(B).filter(A < 9).filter(A + 1 > 0).filter(A > 1).filter(col("c"))
    assert filters(query) == 3
    assert_agreement(
        lambda f: f.filter(B).filter(A < 9).filter(A + 1 > 0).filter(A > 1).filter(col("c"))
    )


@pytest.mark.parametrize(
    ("prepare", "predicates"),
    [
        pytest.param(lambda f: f.select("b", "a"), (B, A > 0), id="projection"),
        pytest.param(lambda f: f.with_columns((A > 0).alias("new")), (B, A > 0), id="added-column"),
        pytest.param(lambda f: f.group_by("a").agg(B.first()), (B, A > 0), id="aggregate"),
        pytest.param(lambda f: f.join(DF.select("a"), on="a"), (B, A > 0), id="joined-key"),
        pytest.param(lambda f: f.rename({"b": "x", "c": "b"}), (B, A > 0), id="renamed-column"),
        pytest.param(lambda f: f.drop("s"), (B, A > 0), id="dropped-column"),
    ],
)
def test_derived_schemas_allow_combination(
    prepare: Pipeline, predicates: tuple[Expr, Expr]
) -> None:
    def build(frame: Frame) -> Frame:
        return prepare(frame).filter(predicates[0]).filter(predicates[1])

    assert filters(build(DF.lazy())) == 1
    assert_agreement(build)


@pytest.mark.parametrize(
    ("expression", "dtype", "rows"),
    [
        pytest.param(col("flag").cast(Int64), Int64, [(1,), (0,)], id="cast"),
        pytest.param(-col("a"), Int64, [(-3,), (-6,)], id="negate"),
        pytest.param(col("a") + 2, Int64, [(5,), (8,)], id="add"),
        pytest.param(col("a") - 2, Int64, [(1,), (4,)], id="subtract"),
        pytest.param(col("a") * 0.5, Float64, [(1.5,), (3.0,)], id="mixed-multiply"),
        pytest.param(col("a") / 2, Float64, [(1.5,), (3.0,)], id="divide"),
        pytest.param(col("a").sum().over("flag"), Int64, [(3,), (6,)], id="partitioned-sum"),
    ],
)
def test_inferred_dtype_matches_successful_projection(
    expression: Expr, dtype: DType, rows: list[tuple[CellValue, ...]]
) -> None:
    frame = DataFrame({"a": [3, 6], "flag": [True, False]})
    selected = frame.lazy().select(expression.alias("out")).collect(optimize=False)
    assert selected.schema == {"out": dtype}
    assert selected.rows() == rows
    assert result_dtype(expression, dict(frame.schema)) is dtype


def test_schema_inferred_after_dropping_every_column() -> None:
    query = (
        DataFrame({"a": [1, 2]})
        .lazy()
        .drop("a")
        .with_columns(lit(True).alias("keep"))
        .filter(col("keep"))
        .filter(col("keep"))
    )
    assert filters(query) == 1
    assert query.collect().rows() == query.collect(optimize=False).rows() == [(True,), (True,)]


def test_schema_inferred_after_renaming_every_column() -> None:
    query = (
        DataFrame({"a": [1, 2, 3], "b": [7, 1, 9]})
        .lazy()
        .rename({"a": "x", "b": "y"})
        .filter(col("x") > 1)
        .filter(col("y") > 5)
    )
    assert filters(query) == 1
    assert "RENAME ['a' -> 'x', 'b' -> 'y']" in optimized(query).splitlines()[1]
    assert query.collect().rows() == query.collect(optimize=False).rows() == [(3, 9)]


def test_folds_scalar_subexpression_in_unpushable_predicate() -> None:
    query = DataFrame({"a": [1, 2, 3]}).lazy().filter(col("a") + (lit(1) + 2) > 4)
    assert "FILTER [((col('a') + lit(3)) > lit(4))]" in optimized(query)
    assert query.collect().rows() == query.collect(optimize=False).rows() == [(2,), (3,)]


@pytest.mark.parametrize(
    "prepare",
    [
        pytest.param(lambda f: f.with_columns(A.cum_max().alias("new")), id="cumulative-output"),
        pytest.param(
            lambda f: f.with_columns(A.sum().over("s").cast(Int64).rank().alias("new")),
            id="ranked-group-aggregate",
        ),
        pytest.param(
            lambda f: f.group_by("a", "b").agg(A.cum_sum().max().alias("new")),
            id="aggregate-of-cumulative",
        ),
    ],
)
def test_unknown_dtypes_prevent_combination(prepare: Pipeline) -> None:
    df = DF.filter(A < 100)

    def build(frame: Frame) -> Frame:
        return prepare(frame).filter(col("new") > 0).filter(B)

    assert filters(build(df.lazy())) == 2
    assert_agreement(build, df)


@pytest.mark.parametrize(
    "prepare",
    [
        pytest.param(lambda f: f.select("b", "a", A), id="duplicate-projection"),
        pytest.param(lambda f: f.with_columns(A, A * 2), id="duplicate-addition"),
        pytest.param(lambda f: f.drop("s", "s"), id="duplicate-drop"),
        pytest.param(lambda f: f.drop("missing"), id="missing-drop"),
        pytest.param(lambda f: f.rename({"c": "b"}), id="rename-collision"),
        pytest.param(lambda f: f.rename({"missing": "x"}), id="missing-rename-source"),
        pytest.param(lambda f: f.join(DF.select("b"), on="a"), id="missing-join-key"),
        pytest.param(
            lambda f: f.join(DF.select("b"), left_on="a", right_on="b"), id="join-dtype-mismatch"
        ),
        pytest.param(lambda f: f.group_by("a").agg(A.sum()), id="aggregate-shadows-key"),
    ],
)
def test_invalid_schemas_prevent_combination(prepare: Pipeline) -> None:
    def build(frame: Frame) -> Frame:
        return prepare(frame).filter(B).filter(A > 0)

    assert filters(build(DF.lazy())) == 2
    assert_same_failure(build, SchemaError)


FAILING_QUERIES: list[Any] = [
    pytest.param(
        lambda f: f.filter(col("missing")).filter(B),
        ColumnNotFoundError,
        id="missing-first-predicate",
    ),
    pytest.param(
        lambda f: f.filter(B).filter(col("missing") > 0),
        ColumnNotFoundError,
        id="missing-second-predicate",
    ),
    pytest.param(
        lambda f: f.filter(B & col("missing")).filter(B),
        ColumnNotFoundError,
        id="missing-conjunction-operand",
    ),
    pytest.param(
        lambda f: f.filter(col("missing")).filter(col("absent")),
        ColumnNotFoundError,
        id="two-missing-predicates",
    ),
    pytest.param(lambda f: f.filter(A).filter(B), SchemaError, id="nonboolean-first-predicate"),
    pytest.param(lambda f: f.filter(B).filter(A), SchemaError, id="nonboolean-second-predicate"),
    pytest.param(lambda f: f.filter(B).filter(A & B), SchemaError, id="nonboolean-conjunction"),
    pytest.param(lambda f: f.filter(B).filter(~A), SchemaError, id="nonboolean-negation"),
    pytest.param(lambda f: f.filter(A > "x").filter(B), SchemaError, id="incompatible-ordering"),
    pytest.param(
        lambda f: f.filter(B).filter(B > A), SchemaError, id="mixed-boolean-numeric-ordering"
    ),
    pytest.param(lambda f: f.filter(B).filter(UNTYPED), SchemaError, id="untyped-null-second"),
    pytest.param(lambda f: f.filter(UNTYPED).filter(B), SchemaError, id="untyped-null-first"),
    pytest.param(
        lambda f: f.filter(B).filter(A > OVERFLOW), ComputeError, id="overflowing-predicate"
    ),
    pytest.param(
        lambda f: f.filter(lit(False)).filter(col("s").cast(Int64) > "x"),
        SchemaError,
        id="empty-filter-incompatible-comparison",
    ),
    pytest.param(
        lambda f: f.filter(col("s").cast(Int64) > 0).filter(col("missing")),
        ComputeError,
        id="cast-before-missing-column",
    ),
    pytest.param(
        lambda f: f.filter(lit(False)).filter(lit("x").cast(Int64) > 0),
        ComputeError,
        id="empty-filter-invalid-literal-cast",
    ),
    pytest.param(
        lambda f: f.with_columns(OVERFLOW.alias("x")).filter(col("missing")),
        ComputeError,
        id="overflow-before-missing-column",
    ),
    pytest.param(
        lambda f: f.select(A + 1, lit("x").cast(Int64)), ComputeError, id="two-failing-projections"
    ),
    pytest.param(
        lambda f: f.select(lit("x").cast(Int64).alias("n"), col("missing")),
        ComputeError,
        id="cast-before-missing-projection",
    ),
    pytest.param(
        lambda f: f.select((lit(1) + 1).alias("a"), "a"), SchemaError, id="folded-duplicate-output"
    ),
    pytest.param(
        lambda f: f.group_by("s").agg(lit(1) + 1), ShapeError, id="folded-invalid-agg-root"
    ),
    pytest.param(
        lambda f: f.group_by("s").agg((lit(1) + 1).sum().over("a").sum()),
        ShapeError,
        id="nested-over",
    ),
    pytest.param(
        lambda f: f.select(A.sum().over(A.sum() > (lit(1) + 1))),
        ShapeError,
        id="aggregation-in-folded-over-key",
    ),
    pytest.param(
        lambda f: f.sort(OVERFLOW).filter(B).filter(A > 0), ComputeError, id="overflowing-sort-key"
    ),
    pytest.param(
        lambda f: f.join(f.select("s", OVERFLOW), on="s").filter(col("missing")),
        ComputeError,
        id="overflowing-join-input",
    ),
    pytest.param(
        lambda f: f.drop("s").filter(B).filter(col("s") == "x"),
        ColumnNotFoundError,
        id="missing-dropped-column",
    ),
]


@pytest.mark.parametrize(("build", "error"), FAILING_QUERIES)
def test_first_errors_are_preserved(build: Pipeline, error: type[Exception]) -> None:
    assert_same_failure(build, error)


def test_optimization_leaves_the_original_plan_unchanged() -> None:
    query = DF.lazy().filter(B).filter(A > (lit(1) + 1)).select((lit(1) + 1).alias("n"))
    original = query._plan
    before = query.explain(optimize=False)
    after = query.explain(optimize=True)
    assert before != after
    assert query.collect().rows() == query.collect(optimize=False).rows() == [(2,), (2,)]
    assert query._plan is original
    assert query.explain(optimize=False) == before
    assert query.explain(optimize=True) == after
    assert query.explain() == after


def test_unchanged_subplans_are_shared() -> None:
    base = DF.lazy().sort("a").head(3)
    query = base.join(base, on="a").vstack(base.join(base, on="a"))
    assert optimize_plan(query._plan) is query._plan
    changed = base.with_columns((lit(1) + 1).alias("n"))
    result = optimize_plan(changed._plan)
    assert isinstance(result, plan.WithColumns)
    assert result.child is base._plan


def test_optimizing_executes_no_operation(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise AssertionError("operation executed")

    query = DF.lazy().filter(B).filter(A > 0).select((lit(1) + 1).alias("n"))
    for method in ("filter", "select", "_evaluate", "_take"):
        monkeypatch.setattr(DataFrame, method, fail)
    assert filters(query) == 1


def test_with_children_reuses_unchanged_nodes() -> None:
    expr = col("a") + col("b")
    assert isinstance(expr, Binary)
    assert with_children(expr, (expr.left, expr.right)) is expr
    leaf = lit(1)
    assert with_children(leaf, ()) is leaf


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        pytest.param(None, "zip() argument 2 is longer than argument 1", id="missing"),
        pytest.param(col("c"), "zip() argument 2 is shorter than argument 1", id="extra"),
    ],
)
def test_with_children_rejects_unchanged_operands_of_the_wrong_arity(
    extra: Expr | None, message: str
) -> None:
    expr = col("a") + col("b")
    assert isinstance(expr, Binary)
    children = (expr.left,) if extra is None else (expr.left, expr.right, extra)
    with pytest.raises(ValueError) as failure:
        with_children(expr, children)
    assert str(failure.value) == message


def test_with_children_rebuilds_changed_operands_in_order() -> None:
    left, right = col("a"), col("b")
    rebuilt = with_children(col("a") + col("b"), (right, left))
    assert format_expr(rebuilt) == "(col('b') + col('a'))"
    over = col("a").sum().over("b", "c")
    moved = with_children(over, (col("f").max(), left, right))
    assert format_expr(moved) == "col('f').max().over(col('a'), col('b'))"


@pytest.mark.parametrize(
    "operand",
    [lit(1), col("a"), col("a") + 1, col("a").sum().alias("s")],
    ids=["literal", "column", "row-local", "aliased"],
)
def test_with_children_keeps_the_over_operand_an_aggregation_or_window(operand: Expr) -> None:
    over = col("a").sum().over("b")
    with pytest.raises(ShapeError, match="^over requires a root aggregation or window operation$"):
        with_children(over, (operand, col("b")))
    for window in (col("a").cum_sum(), col("a").rolling_max(2), col("a").rank(), col("a").shift(1)):
        assert format_expr(with_children(over, (window, col("b")))).endswith(".over(col('b'))")
