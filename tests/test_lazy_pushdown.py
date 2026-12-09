from collections.abc import Callable
from functools import partial
from math import nan
from typing import Any

import pytest
from helpers import assert_fails
from hypothesis import given
from hypothesis import strategies as st
from strategies import scalar_bits, values

from miniframe import (
    Boolean,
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
from miniframe.dtype import INT64_MAX
from miniframe.expr import referenced_columns
from miniframe.lazy import plan
from miniframe.lazy.explain import explain
from miniframe.lazy.optimizer import optimize_plan
from miniframe.ops.join import JoinMode

type Frame = Any
type Pipeline = Callable[[Frame], Frame]

A, B, F, S = col("a"), col("b"), col("f"), col("s")
SCHEMA: dict[str, DType] = {"a": Int64, "b": Int64, "f": Float64, "s": String}
DATA: dict[str, list[CellValue]] = {
    "a": [3, 1, None, 2, 1, INT64_MAX],
    "b": [1, 0, 2, None, 5, 7],
    "f": [0.5, nan, -0.0, None, 2.0, 0.0],
    "s": ["x", "y", None, "x", "", "1"],
}
DF = DataFrame(DATA, schema=SCHEMA)
LEFT = DF.select("a", "b", "f")
RIGHT = DataFrame({"a": [1, 3, 1, None], "f": [1.0, nan, None, 4.0], "v": [10, None, 30, 40]})
SOURCE = "SOURCE ['a': Int64, 'b': Int64, 'f': Float64, 's': String] rows=6"
LEFT_SOURCE = "SOURCE ['a': Int64, 'b': Int64, 'f': Float64] rows=6"
RIGHT_SOURCE = "SOURCE ['a': Int64, 'f': Float64, 'v': Int64] rows=4"
JOIN = "JOIN [how='{}', on=['a'], suffix='_right']"


def contents(df: DataFrame) -> tuple[object, ...]:
    rows = [tuple(map(scalar_bits, row)) for row in df.rows()]
    return df.shape, list(df.schema.items()), rows


def optimized(query: Frame) -> str:
    text: str = query.explain(optimize=True)
    return text


def tree(*lines: str) -> str:
    return "\n".join(lines)


def test_invalid_drop_keeps_safe_prefix_optimized_and_sibling_unchanged() -> None:
    prefix = DF.lazy().select("a", "b").filter(A.is_not_null()).filter(B > 0)
    sibling = prefix.select("a")
    original = sibling.explain(optimize=False)
    deferred: Frame = prefix
    invalid = deferred.drop([]).select("a")
    description = optimized(invalid)
    assert "DROP [<list>]" in description
    assert description.count("FILTER [") == 1
    assert "SELECT ['a', 'b']" in description
    for optimize in (False, True):
        assert_fails(
            partial(invalid.collect, optimize=optimize),
            SchemaError,
            "column name must be a string",
            DF,
        )
        assert sibling.collect(optimize=optimize).rows() == [(3,), (1,), (INT64_MAX,)]
    assert sibling.explain(optimize=False) == original


def assert_agreement(build: Pipeline, df: DataFrame = DF) -> None:
    expected = contents(build(df))
    query = build(df.lazy())
    original = query.explain(optimize=False)
    for optimize in (True, False, True):
        assert contents(query.collect(optimize=optimize)) == expected
    once = optimize_plan(query._plan)
    assert explain(optimize_plan(once)) == explain(once)
    assert query.explain(optimize=False) == original


def assert_same_failure(build: Pipeline, error: type[Exception], df: DataFrame = DF) -> None:
    with pytest.raises(error) as expected:
        build(df)
    query = build(df.lazy())
    query.explain(optimize=True)
    for optimize in (True, False):
        with pytest.raises(error) as caught:
            query.collect(optimize=optimize)
        assert type(caught.value) is type(expected.value)
        assert str(caught.value) == str(expected.value)


def join(
    frame: Frame, how: JoinMode = "inner", right: DataFrame = RIGHT, suffix: str = "_right"
) -> Frame:
    return frame.join(right, on="a", how=how, suffix=suffix)


PUSHED: list[Any] = [
    pytest.param(
        DF,
        lambda f: f.select("b", "a").filter(A > 1),
        tree(
            "SELECT ['b', 'a']",
            "  FILTER [(col('a') > lit(1))]",
            "    SELECT ['a', 'b']",
            f"      {SOURCE}",
        ),
        [(1, 3), (None, 2), (7, INT64_MAX)],
        id="select",
    ),
    pytest.param(
        DF,
        lambda f: f.select(B.alias("a"), A.alias("x").alias("b")).filter(
            (col("b") > 1) & col("a").is_not_null()
        ),
        tree(
            "SELECT [col('b').alias('a'), col('a').alias('x').alias('b')]",
            "  FILTER [((col('a') > lit(1)) & col('b').is_not_null())]",
            "    SELECT ['a', 'b']",
            f"      {SOURCE}",
        ),
        [(1, 3), (7, INT64_MAX)],
        id="swapped-aliases",
    ),
    pytest.param(
        DF,
        lambda f: f.select("a", S.is_null().alias("n"), lit(1)).filter(A == 1),
        tree(
            "SELECT ['a', col('s').is_null().alias('n'), lit(1)]",
            "  FILTER [(col('a') == lit(1))]",
            "    SELECT ['a', 's']",
            f"      {SOURCE}",
        ),
        [(1, False, 1), (1, False, 1)],
        id="select-total-expressions",
    ),
    pytest.param(
        LEFT,
        lambda f: f.with_columns(A.is_null().alias("missing"), B.alias("f")).filter(A > 2),
        tree(
            "WITH_COLUMNS [col('a').is_null().alias('missing'), col('b').alias('f')]",
            "  FILTER [(col('a') > lit(2))]",
            f"    {LEFT_SOURCE}",
        ),
        [(3, 1, 1, False), (INT64_MAX, 7, 7, False)],
        id="with-columns",
    ),
    pytest.param(
        LEFT,
        lambda f: join(f).filter(B > 2),
        tree(
            JOIN.format("inner"),
            "  LEFT: FILTER [(col('b') > lit(2))]",
            f"    {LEFT_SOURCE}",
            f"  RIGHT: {RIGHT_SOURCE}",
        ),
        [(1, 5, 2.0, 1.0, 10), (1, 5, 2.0, None, 30)],
        id="inner-left-side",
    ),
    pytest.param(
        LEFT,
        lambda f: join(f).filter(col("v") > 20),
        tree(
            JOIN.format("inner"),
            f"  LEFT: {LEFT_SOURCE}",
            "  RIGHT: FILTER [(col('v') > lit(20))]",
            f"    {RIGHT_SOURCE}",
        ),
        [(1, 0, nan, None, 30), (1, 5, 2.0, None, 30)],
        id="inner-right-side",
    ),
    pytest.param(
        LEFT,
        lambda f: join(f).filter(col("f_right") >= 1.0),
        tree(
            JOIN.format("inner"),
            f"  LEFT: {LEFT_SOURCE}",
            "  RIGHT: FILTER [(col('f') >= lit(1.0))]",
            f"    {RIGHT_SOURCE}",
        ),
        [(1, 0, nan, 1.0, 10), (1, 5, 2.0, 1.0, 10)],
        id="inner-suffixed",
    ),
    pytest.param(
        LEFT,
        lambda f: f.join(RIGHT.rename({"v": "v_x", "f": "v"}), on="a", suffix="_x").filter(
            col("v_x") == 10
        ),
        tree(
            "JOIN [how='inner', on=['a'], suffix='_x']",
            f"  LEFT: {LEFT_SOURCE}",
            "  RIGHT: FILTER [(col('v_x') == lit(10))]",
            "    SOURCE ['a': Int64, 'v': Float64, 'v_x': Int64] rows=4",
        ),
        [(1, 0, nan, 1.0, 10), (1, 5, 2.0, 1.0, 10)],
        id="literal-suffix-name",
    ),
    pytest.param(
        LEFT,
        lambda f: join(f, "left").filter(A > 1),
        tree(
            JOIN.format("left"),
            "  LEFT: FILTER [(col('a') > lit(1))]",
            f"    {LEFT_SOURCE}",
            f"  RIGHT: {RIGHT_SOURCE}",
        ),
        [(3, 1, 0.5, nan, None), (2, None, None, None, None), (INT64_MAX, 7, 0.0, None, None)],
        id="left-left-side",
    ),
    pytest.param(
        LEFT,
        lambda f: (
            f.join(RIGHT, left_on="b", right_on="a")
            .filter(B > 2 - lit(1))
            .filter(col("v").is_null())
        ),
        tree(
            "JOIN [how='inner', left_on=['b'], right_on=['a'], suffix='_right']",
            "  LEFT: FILTER [(col('b') > lit(1))]",
            f"    {LEFT_SOURCE}",
            "  RIGHT: FILTER [col('v').is_null()]",
            f"    {RIGHT_SOURCE}",
        ),
        [],
        id="separate-keys-both-sides",
    ),
    pytest.param(
        LEFT,
        lambda f: (
            join(f)
            .select(col("v").alias("w"), "b")
            .with_columns(B.is_null().alias("n"))
            .filter(col("w") > lit(5) * 4)
            .filter(lit(True) & (B < 3 + lit(1)))
        ),
        tree(
            "WITH_COLUMNS [col('b').is_null().alias('n')]",
            "  SELECT [col('v').alias('w'), 'b']",
            f"    {JOIN.format('inner')}",
            "      LEFT: FILTER [(lit(True) & (col('b') < lit(4)))]",
            "        SELECT ['a', 'b']",
            f"          {LEFT_SOURCE}",
            "      RIGHT: FILTER [(col('v') > lit(20))]",
            "        SELECT ['a', 'v']",
            f"          {RIGHT_SOURCE}",
        ),
        [(30, 0, False)],
        id="all-rules",
    ),
]


@pytest.mark.parametrize(("df", "build", "text", "rows"), PUSHED)
def test_predicates_move_towards_the_source(
    df: DataFrame, build: Pipeline, text: str, rows: list[tuple[CellValue, ...]]
) -> None:
    query = build(df.lazy())
    assert optimized(query) == text
    expected = [tuple(map(scalar_bits, row)) for row in rows]
    assert [tuple(map(scalar_bits, row)) for row in query.collect().rows()] == expected
    for frame in (df, df.head(0)):
        assert_agreement(build, frame)


BARRIERS: list[Any] = [
    pytest.param(lambda f: f.select("a", S.cast(Int64)).filter(A == 3), id="cast"),
    pytest.param(lambda f: f.select("b", A * 1).filter(B > 1), id="arithmetic"),
    pytest.param(lambda f: f.select("b", A.max().alias("m")).filter(B > 1), id="aggregate"),
    pytest.param(lambda f: f.with_columns(F.cum_max().alias("m")).filter(B > 1), id="cumulative"),
    pytest.param(lambda f: f.with_columns(F.rolling_max(2).alias("m")).filter(B > 1), id="rolling"),
    pytest.param(lambda f: f.with_columns(A.rank().alias("m")).filter(B > 1), id="rank"),
    pytest.param(lambda f: f.with_columns(A.shift(1).alias("m")).filter(B > 1), id="shift"),
    pytest.param(lambda f: f.with_columns(A.max().over("s").alias("m")).filter(B > 1), id="over"),
    pytest.param(lambda f: f.with_columns(A.fill_null(0).alias("m")).filter(B > 1), id="fill"),
    pytest.param(lambda f: f.with_columns(B.alias("a")).filter(A > 1), id="replaced"),
    pytest.param(lambda f: f.with_columns(A).filter(A > 1), id="replaced-by-itself"),
    pytest.param(lambda f: f.with_columns(B.alias("new")).filter(col("new") > 1), id="created"),
    pytest.param(lambda f: f.with_columns(lit("x").alias("t")).filter(B > 1), id="text-literal"),
    pytest.param(lambda f: f.select("b", lit("x").alias("t")).filter(B > 1), id="select-text"),
    pytest.param(lambda f: f.select("b", B.is_null().alias("n")).filter(col("n")), id="computed"),
    pytest.param(lambda f: f.select("a", "b").filter(B + 1 > 1), id="failing-predicate"),
    pytest.param(lambda f: f.select("a", "b").filter(B == B.max()), id="nonlocal-predicate"),
    pytest.param(lambda f: f.select("a", "b").filter(B.cum_max() > 1), id="window-predicate"),
    pytest.param(lambda f: f.sort("b").filter(B > 1), id="sort"),
    pytest.param(lambda f: f.head(4).filter(B > 1), id="slice"),
    pytest.param(lambda f: f.unique(["a"]).filter(B > 1), id="unique"),
    pytest.param(lambda f: join(f).filter(B > 1), id="join-with-text"),
    pytest.param(lambda f: join(f.drop("s")).filter(B < col("v")), id="both-sides"),
    pytest.param(lambda f: join(f.drop("s")).filter(B + 1 > 1), id="join-arithmetic"),
    pytest.param(lambda f: join(f.drop("s")).filter(B.cum_max() > 1), id="join-window"),
    pytest.param(lambda f: join(f.drop("s"), "right").filter(B > 1), id="right-join"),
    pytest.param(lambda f: join(f.drop("s"), "right").filter(col("v") > 1), id="right-payload"),
    pytest.param(lambda f: join(f.drop("s"), "full").filter(A > 1), id="full-join"),
    pytest.param(lambda f: join(f.drop("s"), "left").filter(col("v") > 20), id="left-payload"),
    pytest.param(lambda f: join(f.drop("s"), "left").filter(col("v").is_null()), id="left-null"),
    pytest.param(
        lambda f: join(f.drop("s"), "left").filter(B.is_null() | (col("v") > 1)), id="left-both"
    ),
]


@pytest.mark.parametrize("build", BARRIERS)
def test_predicates_stay_above_barriers(build: Pipeline) -> None:
    df = DataFrame(DATA | {"s": ["1", "2", None, "3", "4", "5"]}, schema=SCHEMA)
    df = df.filter(A.is_null() | (A < 9))
    query = build(df.lazy())
    assert optimized(query).startswith("FILTER [")
    assert optimized(query).count("FILTER") == 1
    for frame in (df, df.head(0)):
        assert_agreement(build, frame)


def test_safe_predicate_passes_a_stuck_safe_predicate() -> None:
    def build(frame: Frame) -> Frame:
        return frame.with_columns(A.is_null().alias("n")).filter(~col("n")).filter(B > 1)

    assert optimized(build(LEFT.lazy())) == tree(
        "FILTER [(~col('n'))]",
        "  WITH_COLUMNS [col('a').is_null().alias('n')]",
        "    FILTER [(col('b') > lit(1))]",
        f"      {LEFT_SOURCE}",
    )
    assert_agreement(build, LEFT)


def test_predicate_does_not_pass_an_unsafe_predicate() -> None:
    def build(frame: Frame) -> Frame:
        return frame.select("b", "a").filter(B + 1 > 1).filter(A > 0)

    assert optimized(build(LEFT.lazy())).startswith(
        "FILTER [(col('a') > lit(0))]\n  FILTER [((col('b') + lit(1)) > lit(1))]\n    SELECT"
    )
    assert_agreement(build, LEFT)


STUDENTS = DataFrame({"id": [1, 2, 3]})
SCORES = DataFrame({"id": [1, 2], "score": [5, 20]})


def scored(frame: Frame, how: JoinMode = "left") -> Frame:
    return frame.join(SCORES, on="id", how=how)


@pytest.mark.parametrize(
    ("predicate", "rows"),
    [
        (col("score") > 10, [(2, 20)]),
        (col("score").is_null(), [(3, None)]),
        (col("score").is_null() | (col("score") > 10), [(2, 20), (3, None)]),
        (~(col("score") > 10), [(1, 5)]),
    ],
)
def test_left_join_keeps_right_predicates_above(
    predicate: Expr, rows: list[tuple[CellValue, ...]]
) -> None:
    query = scored(STUDENTS.lazy()).filter(predicate)
    result = optimize_plan(query._plan)
    assert isinstance(result, plan.Filter)
    assert isinstance(result.child, plan.Join)
    assert isinstance(result.child.right, plan.Source)
    assert scored(STUDENTS).filter(predicate).rows() == rows
    assert query.collect(optimize=False).rows() == rows
    assert query.collect(optimize=True).rows() == rows


def test_pushing_into_the_right_of_a_left_join_would_be_wrong() -> None:
    for predicate, rows, moved in [
        (col("score") > 10, [(2, 20)], [(1, None), (2, 20), (3, None)]),
        (col("score").is_null(), [(3, None)], [(1, None), (2, None), (3, None)]),
    ]:
        correct = scored(STUDENTS.lazy()).filter(predicate)
        wrong = STUDENTS.lazy().join(SCORES.lazy().filter(predicate), on="id", how="left")
        assert wrong.collect(optimize=False).rows() == moved
        assert correct.collect().rows() == rows
    residual = wrong.filter(col("score").is_null())
    assert residual.collect(optimize=False).rows() == [(1, None), (2, None), (3, None)]


PRUNED: list[Any] = [
    pytest.param(
        lambda f: f.filter(B > 0).select("a"),
        ["SELECT ['a']", "FILTER [(col('b') > lit(0))]", "SELECT ['a', 'b']", SOURCE],
        id="filter",
    ),
    pytest.param(
        lambda f: f.filter(A.max().over("s") > 0).select("f"),
        [
            "SELECT ['f']",
            "FILTER [(col('a').max().over(col('s')) > lit(0))]",
            "SELECT ['a', 'f', 's']",
            SOURCE,
        ],
        id="nested-dependencies",
    ),
    pytest.param(
        lambda f: f.sort(["s", F * 2], descending=[True, False]).select("b", "a"),
        [
            "SELECT ['b', 'a']",
            "SORT ['s', (col('f') * lit(2))] descending=[True, False], nulls_last=False",
            SOURCE,
        ],
        id="sort-needs-everything",
    ),
    pytest.param(
        lambda f: f.sort(F * 2, nulls_last=True).select("s"),
        [
            "SELECT ['s']",
            "SORT [(col('f') * lit(2))] descending=False, nulls_last=True",
            "SELECT ['f', 's']",
            SOURCE,
        ],
        id="sort",
    ),
    pytest.param(
        lambda f: f.with_columns((F * 2).alias("f"), B.alias("new")).filter(F > 0).select("a"),
        [
            "SELECT ['a']",
            "FILTER [(col('f') > lit(0))]",
            "SELECT ['a', 'f']",
            "WITH_COLUMNS [(col('f') * lit(2)).alias('f')]",
            SOURCE,
        ],
        id="with-columns-replacement",
    ),
    pytest.param(
        lambda f: f.select("a", B.alias("x"), "f", lit("x").alias("t")).sort("x").select("a"),
        [
            "SELECT ['a']",
            "SORT ['x'] descending=False, nulls_last=False",
            "SELECT ['a', 'x']",
            "SELECT ['a', col('b').alias('x'), lit('x').alias('t')]",
            SOURCE,
        ],
        id="select-keeps-variable-width-literal",
    ),
    pytest.param(
        lambda f: f.head(4).tail(3).select("b"),
        ["TAIL [3]", "HEAD [4]", "SELECT ['b']", SOURCE],
        id="slice",
    ),
    pytest.param(
        lambda f: f.unique(["b", "a"]).select("f"),
        ["SELECT ['f']", "UNIQUE ['b', 'a']", "SELECT ['a', 'b', 'f']", SOURCE],
        id="unique-subset",
    ),
    pytest.param(
        lambda f: f.unique([]).select("f"),
        ["UNIQUE []", "SELECT ['f']", SOURCE],
        id="unique-empty-subset",
    ),
    pytest.param(
        lambda f: f.unique().select("f"),
        ["SELECT ['f']", "UNIQUE [*]", SOURCE],
        id="unique-all",
    ),
    pytest.param(
        lambda f: f.drop_nulls(["s"]).select("f"),
        ["SELECT ['f']", "DROP_NULLS ['s']", "SELECT ['f', 's']", SOURCE],
        id="drop-nulls-subset",
    ),
    pytest.param(
        lambda f: f.drop_nulls([]).select("f"),
        ["DROP_NULLS []", "SELECT ['f']", SOURCE],
        id="drop-nulls-empty-subset",
    ),
    pytest.param(
        lambda f: f.drop_nulls().select("f"),
        ["SELECT ['f']", "DROP_NULLS [*]", SOURCE],
        id="drop-nulls-all",
    ),
    pytest.param(
        lambda f: f.sort("f").drop("s").rename({"a": "x"}).select("x"),
        [
            "SELECT ['x']",
            "RENAME ['a' -> 'x']",
            "DROP ['s']",
            "SORT ['f'] descending=False, nulls_last=False",
            "SELECT ['a', 'f', 's']",
            SOURCE,
        ],
        id="drop-and-rename",
    ),
    pytest.param(
        lambda f: f.sort("a").group_by("s").agg(F.max().alias("m"), B.count()).select("m"),
        [
            "SELECT ['m']",
            "GROUP_BY ['s'] AGG [col('f').max().alias('m'), col('b').count()]",
            "SORT ['a'] descending=False, nulls_last=False",
            SOURCE,
        ],
        id="group-keeps-reductions",
    ),
    pytest.param(
        lambda f: f.sort("a").group_by("b").agg(F.max().alias("m")).select("m"),
        [
            "SELECT ['m']",
            "GROUP_BY ['b'] AGG [col('f').max().alias('m')]",
            "SORT ['a'] descending=False, nulls_last=False",
            "SELECT ['a', 'b', 'f']",
            SOURCE,
        ],
        id="group",
    ),
    pytest.param(
        lambda f: f.filter(B > 0).select(),
        ["SELECT []", "FILTER [(col('b') > lit(0))]", "SELECT ['b']", SOURCE],
        id="empty-projection",
    ),
    pytest.param(
        lambda f: f.filter(lit(True)).select(),
        ["FILTER [lit(True)]", "SELECT []", SOURCE],
        id="no-columns",
    ),
    pytest.param(
        lambda f: f.vstack(DF).sort("a").select("b"),
        [
            "SELECT ['b']",
            "SORT ['a'] descending=False, nulls_last=False",
            "SELECT ['a', 'b']",
            "VSTACK",
        ],
        id="vstack-barrier",
    ),
]


@pytest.mark.parametrize(("build", "lines"), PRUNED)
def test_unused_columns_are_dropped_early(build: Pipeline, lines: list[str]) -> None:
    text = optimized(build(DF.lazy()))
    expected = [" " * 2 * depth + line for depth, line in enumerate(lines)]
    assert text.splitlines()[: len(expected)] == expected
    small = DF.filter(A.is_null() | (A < 9))
    for df in (DF, small, DF.head(0)):
        assert_agreement(build, df)


def test_join_inputs_are_pruned_and_suffixes_are_stable() -> None:
    def build(frame: Frame) -> Frame:
        return join(frame).select("f_right")

    assert optimized(build(LEFT.lazy())) == tree(
        "SELECT ['f_right']",
        f"  {JOIN.format('inner')}",
        "    LEFT: SELECT ['a', 'f']",
        f"      {LEFT_SOURCE}",
        "    RIGHT: SELECT ['a', 'f']",
        f"      {RIGHT_SOURCE}",
    )
    assert_agreement(build, LEFT)


@pytest.mark.parametrize("how", ["inner", "left", "right", "full"])
@pytest.mark.parametrize("names", [(), ("a",), ("v", "b"), ("f",), ("f_right", "a")])
def test_join_projections_agree(how: JoinMode, names: tuple[str, ...]) -> None:
    def build(frame: Frame) -> Frame:
        return join(frame, how).select(*names)

    text = optimized(build(LEFT.lazy()))
    assert ("LEFT: SOURCE" in text) == (how in ("right", "full"))
    assert_agreement(build, LEFT)
    assert_agreement(build, LEFT.head(0))
    assert_agreement(lambda f: join(f.select("a", "s", "f"), how).select("a"))


def test_join_keeps_separate_keys_and_text_outputs() -> None:
    right = RIGHT.with_columns(lit("t").alias("t"))

    def build(frame: Frame) -> Frame:
        return frame.join(right, left_on="b", right_on="a", how="left").select("a")

    assert optimized(build(DF.lazy())) == tree(
        "SELECT ['a']",
        "  JOIN [how='left', left_on=['b'], right_on=['a'], suffix='_right']",
        "    LEFT: SELECT ['a', 'b', 's']",
        f"      {SOURCE}",
        "    RIGHT: SELECT ['a', 't']",
        "      SOURCE ['a': Int64, 'f': Float64, 'v': Int64, 't': String] rows=4",
    )
    assert_agreement(build)


@pytest.mark.parametrize("height", [0, 3])
def test_zero_column_frames_keep_their_height(height: int) -> None:
    df = DataFrame({"a": range(height)}, schema={"a": Int64}).select()
    for build in (
        lambda f: f.filter(lit(True)).select(),
        lambda f: f.filter(lit(None).cast(Boolean)).select(lit(1)),
        lambda f: f.head(2).select(),
        lambda f: f.unique([]).drop_nulls([]).select(lit(1).alias("x")).select(),
        lambda f: f.select().filter(lit(True)).filter(lit(True)),
    ):
        assert_agreement(build, df)


FAILURES: list[Any] = [
    pytest.param(lambda f: f.select("a", S.cast(Int64)).filter(A > 99), ComputeError, id="cast"),
    pytest.param(lambda f: f.select("b", A + 1).filter(B > 99), ComputeError, id="overflow"),
    pytest.param(
        lambda f: f.with_columns((A + 1).alias("n")).filter(B > 99), ComputeError, id="with-columns"
    ),
    pytest.param(
        lambda f: f.select("b", (A + 1).alias("n")).sort("b").select("b"),
        ComputeError,
        id="unused-overflow",
    ),
    pytest.param(
        lambda f: f.with_columns(S.cast(Int64).alias("n")).sort("b").select("b"),
        ComputeError,
        id="unused-cast",
    ),
    pytest.param(
        lambda f: f.group_by("s").agg(A.sum(), (A + B).sum().alias("x")).select("s"),
        ComputeError,
        id="unused-reduction",
    ),
    pytest.param(lambda f: f.sort(A + 1).select("b"), ComputeError, id="sort-key"),
    pytest.param(
        lambda f: f.with_columns(lit(None).alias("n")).select("b"), SchemaError, id="untyped-null"
    ),
    pytest.param(lambda f: f.select("a", "b", "a").filter(A > 0), SchemaError, id="duplicate"),
    pytest.param(
        lambda f: f.select("a", B.alias("a")).select(), SchemaError, id="pruned-duplicate"
    ),
    pytest.param(
        lambda f: f.with_columns(B, (B + 1)).select("a"), SchemaError, id="duplicate-with-columns"
    ),
    pytest.param(
        lambda f: f.select("a", "missing").filter(A > 0), ColumnNotFoundError, id="missing-selected"
    ),
    pytest.param(
        lambda f: f.select("a", "missing").select("a"), ColumnNotFoundError, id="missing-pruned"
    ),
    pytest.param(
        lambda f: f.select("a", "b").filter(F > 0).select("a"),
        ColumnNotFoundError,
        id="unavailable-predicate",
    ),
    pytest.param(
        lambda f: f.select("a").sort("f").select("a"), ColumnNotFoundError, id="unavailable-sort"
    ),
    pytest.param(
        lambda f: f.select("a").unique(["b"]).select("a"),
        ColumnNotFoundError,
        id="unavailable-subset",
    ),
    pytest.param(
        lambda f: f.select("a").with_columns(B.alias("x")).select("a"),
        ColumnNotFoundError,
        id="unavailable-dependency",
    ),
    pytest.param(
        lambda f: f.drop("f").filter(F > 0).select("a"), ColumnNotFoundError, id="dropped"
    ),
    pytest.param(lambda f: f.drop("missing").select("a"), ColumnNotFoundError, id="drop-missing"),
    pytest.param(lambda f: f.drop("f", "f").select("a"), SchemaError, id="drop-repeated"),
    pytest.param(
        lambda f: f.rename({"missing": "x"}).select("a"), ColumnNotFoundError, id="rename-missing"
    ),
    pytest.param(lambda f: f.rename({"f": "b"}).select("a"), SchemaError, id="rename-duplicate"),
    pytest.param(
        lambda f: f.sort("a", descending=[True, False]).select("a"), ShapeError, id="sort-flags"
    ),
    pytest.param(
        lambda f: f.vstack(DF.drop("f")).sort("a").select("a"), SchemaError, id="vstack-columns"
    ),
    pytest.param(
        lambda f: f.vstack(DF.with_columns(A.alias("f"))).select("a"),
        SchemaError,
        id="vstack-dtypes",
    ),
    pytest.param(
        lambda f: f.join(RIGHT, on="missing").filter(B > 0), ColumnNotFoundError, id="join-key"
    ),
    pytest.param(
        lambda f: f.join(RIGHT, left_on="f", right_on="a").filter(B > 0).select("b"),
        SchemaError,
        id="join-dtype",
    ),
    pytest.param(
        lambda f: f.join(RIGHT, left_on=["a", "b"], right_on="a").filter(B > 0),
        SchemaError,
        id="join-counts",
    ),
    pytest.param(
        lambda f: f.join(RIGHT, on="a", suffix="").filter(B > 0).select("a"),
        SchemaError,
        id="suffix-collision",
    ),
    pytest.param(
        lambda f: f.with_columns(B.alias("f_right")).join(RIGHT, on="a").select("b"),
        SchemaError,
        id="pruned-suffix-collision",
    ),
    pytest.param(lambda f: f.join(RIGHT, on=[]).filter(B > 0), SchemaError, id="no-keys"),
    pytest.param(
        lambda f: f.join(RIGHT, on="a", how="outer").filter(B > 0).select("b"),
        ValueError,
        id="join-mode",
    ),
    pytest.param(
        lambda f: f.join(RIGHT, on="a", suffix=1).filter(B > 0).select("b"), TypeError, id="suffix"
    ),
    pytest.param(
        lambda f: f.group_by("s").agg(A).filter(S == "x").select("s"), ShapeError, id="not-reduced"
    ),
]


@pytest.mark.parametrize(("build", "error"), FAILURES)
def test_pushdown_preserves_the_first_error(build: Pipeline, error: type[Exception]) -> None:
    assert_same_failure(build, error)


def test_failing_right_input_still_fails_after_the_left_one() -> None:
    right = RIGHT.lazy().with_columns((A * INT64_MAX).alias("n"))
    query = LEFT.lazy().join(right, on="a").filter(B > 99).select("b")
    assert "LEFT: FILTER" in optimized(query)
    messages = []
    for optimize in (False, True):
        with pytest.raises(ComputeError) as caught:
            query.collect(optimize=optimize)
        messages.append(str(caught.value))
    assert messages[0] == messages[1]


WIDE = DataFrame({"a": [1, 1, 1], "b": [1, 2, 3], "t": ["abcd", "", ""]})
MATCHES = DataFrame({"a": [1, 1, 1], "v": [1, 2, 3]})
MATERIALIZATION: list[Any] = [
    pytest.param(lambda f: f.select("b", lit("abcd")).filter(B > 1), id="select-literal"),
    pytest.param(
        lambda f: f.with_columns(lit("abcd").alias("x")).filter(B > 1), id="with-columns-literal"
    ),
    pytest.param(
        lambda f: f.with_columns(lit("abcd").alias("x")).sort("b").select("b"), id="unused-literal"
    ),
    pytest.param(lambda f: f.join(MATCHES, on="a").filter(B > 1), id="join-left-predicate"),
    pytest.param(lambda f: f.join(MATCHES, on="a").filter(col("v") > 1), id="join-right-predicate"),
    pytest.param(lambda f: f.join(MATCHES, on="a", how="left").filter(B > 1), id="left-join"),
    pytest.param(lambda f: f.join(MATCHES, on="a").select("b"), id="join-unused-left"),
    pytest.param(
        lambda f: f.select("a", "b").join(WIDE.select("a", "t"), on="a").select("b"),
        id="join-unused-right",
    ),
    pytest.param(lambda f: f.vstack(WIDE).vstack(WIDE).select("b"), id="vstack"),
]


@pytest.mark.parametrize("build", MATERIALIZATION)
def test_string_storage_limits_are_still_reported(
    build: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert_agreement(build, WIDE)
    monkeypatch.setattr("miniframe.column._INT32_MAX", 11)
    assert_same_failure(build, ComputeError, WIDE)


SCALAR_FAILURES: list[Any] = [
    pytest.param("\ud800", None, SchemaError, "invalid UTF-8 text", id="invalid-utf8"),
    pytest.param("abcdef", 3, ComputeError, "byte offset exceeds", id="offset-limit"),
]


@pytest.mark.parametrize(("text", "limit", "error", "message"), SCALAR_FAILURES)
@pytest.mark.parametrize(
    "wrap",
    [
        pytest.param(lambda e: e, id="identity"),
        pytest.param(lambda e: ~e.alias("x"), id="negated-alias"),
        pytest.param(lambda e: e.is_null(), id="is-null"),
        pytest.param(lambda e: A.is_null() & e, id="boolean-conjunction"),
    ],
)
@pytest.mark.parametrize("method", ["select", "with_columns"])
def test_unused_failing_scalars_are_not_removed(
    method: str,
    wrap: Callable[[Expr], Expr],
    text: str,
    limit: int | None,
    error: type[Exception],
    message: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if limit is not None:
        monkeypatch.setattr("miniframe.column._INT32_MAX", limit)
    bad = wrap(lit(text) == lit("x")).alias("bad")
    df = DataFrame({"a": [1, 2]})

    def build(frame: Frame) -> Frame:
        items = (bad,) if method == "with_columns" else ("a", bad)
        return getattr(frame, method)(*items).select("a")

    for frame in (df, df.head(0)):
        assert_same_failure(build, error, frame)
        with pytest.raises(error, match=message):
            build(frame.lazy()).collect()


@pytest.mark.parametrize(("text", "limit", "error", "message"), SCALAR_FAILURES)
def test_failing_scalar_predicates_do_not_move(
    text: str,
    limit: int | None,
    error: type[Exception],
    message: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if limit is not None:
        monkeypatch.setattr("miniframe.column._INT32_MAX", limit)
    bad = lit(text) == lit("x")
    right = RIGHT.lazy().with_columns((A * INT64_MAX).alias("n"))
    query = LEFT.lazy().join(right, on="a").filter(bad)
    assert optimized(query).startswith("FILTER [(lit(")
    for optimize in (False, True):
        with pytest.raises(ComputeError, match="Int64 overflow"):
            query.collect(optimize=optimize)
    merged = LEFT.lazy().filter(B > 0).filter(bad)
    assert optimized(merged).count("FILTER") == 2
    assert_same_failure(lambda f: f.filter(B > 0).filter(bad), error, LEFT)
    with pytest.raises(error, match=message):
        merged.collect()


def test_literals_next_to_columns_still_move() -> None:
    def build(frame: Frame) -> Frame:
        return frame.select("b", "s").filter(S != "\ud800").select("b")

    assert optimized(build(DF.lazy())).startswith("SELECT ['b']\n  FILTER")
    assert_agreement(build)


def test_pushdown_reduces_intermediate_work(monkeypatch: pytest.MonkeyPatch) -> None:
    def build(frame: Frame) -> Frame:
        return join(frame).filter(B > 4).sort("v").select("v")

    query = build(LEFT.lazy())
    sizes: list[tuple[int, int]] = []
    take, join_method = DataFrame._take, DataFrame.join

    def counted_take(self: DataFrame, indices: Any) -> DataFrame:
        result = take(self, indices)
        sizes.append(result.shape)
        return result

    def counted_join(self: DataFrame, *args: Any, **kwargs: Any) -> DataFrame:
        result = join_method(self, *args, **kwargs)
        sizes.append(result.shape)
        return result

    monkeypatch.setattr(DataFrame, "_take", counted_take)
    monkeypatch.setattr(DataFrame, "join", counted_join)
    expected = query.collect(optimize=False).rows()
    assert sizes == [(5, 5), (2, 5), (2, 5)]
    sizes.clear()
    assert query.collect(optimize=True).rows() == expected == [(10,), (30,)]
    assert sizes == [(2, 2), (2, 2), (2, 1)]


def test_deep_plans_are_optimized_without_extra_recursion() -> None:
    query: Frame = LEFT.lazy()
    for _ in range(250):
        query = query.with_columns(A.is_null().alias("n")).rename({"n": "m"}).drop("m")
    query = query.filter(B > 4).select("b")
    assert query.collect().rows() == [(5,), (7,)]


def test_rebuilt_safe_filter_allows_further_pushdown() -> None:
    query = (
        DataFrame({"a": [1, 2, 3], "b": [2, 4, 7]})
        .lazy()
        .with_columns((B > 2).alias("new"))
        .filter(col("new"))
        .filter(A > 1)
        .filter(A < 3)
    )
    assert optimized(query).splitlines()[:3] == [
        "FILTER [col('new')]",
        "  WITH_COLUMNS [(col('b') > lit(2)).alias('new')]",
        "    FILTER [((col('a') > lit(1)) & (col('a') < lit(3)))]",
    ]
    assert query.collect().rows() == query.collect(optimize=False).rows() == [(2, 4, True)]


def test_projection_keeps_column_named_literal_beside_bare_with_columns_name() -> None:
    query = (
        DataFrame({"a": [1, 2, 3], "literal": [7, 8, 9], "unused": [4, 5, 6]})
        .lazy()
        .head(2)
        .with_columns("a")
        .select("a", "literal")
    )
    assert query.collect().rows() == query.collect(optimize=False).rows() == [(1, 7), (2, 8)]


def test_projection_does_not_hide_a_rename_collision() -> None:
    query = DataFrame({"a": [1], "b": [2], "c": [3]}).lazy().head(1).rename({"a": "b"}).select("c")
    for optimize in (False, True):
        with pytest.raises(SchemaError, match="^renaming produces duplicate column names$"):
            query.collect(optimize=optimize)


def test_projection_stays_above_join_with_unproven_key_dtypes() -> None:
    left = DataFrame({"a": [1, 2, 3], "b": [2, 4, 7], "unused": [7, 8, 9]}).lazy()
    right = DataFrame({"a": [1, 2, 4], "payload": [10, 20, 30]}).lazy()
    key = A.cum_sum().alias("key")
    query = left.with_columns(key).join(right.with_columns(key), on="key").select("b")
    explanation = optimized(query)
    assert explanation.count("SELECT ") == 1
    assert "LEFT: WITH_COLUMNS" in explanation and "RIGHT: WITH_COLUMNS" in explanation
    assert query.collect().rows() == query.collect(optimize=False).rows() == [(2,), (4,)]


def safe_filters(schema: dict[str, DType]) -> st.SearchStrategy[Expr]:
    predicates: list[Expr] = [lit(True) | lit(None)]
    for name, dtype in schema.items():
        column = col(name)
        predicates += [column.is_null(), ~column.is_null()]
        if dtype is Boolean:
            predicates += [column, ~column]
        elif dtype.is_numeric:
            predicates += [column > 0, ~(column <= lit(1) - 1), column != column]
        else:
            predicates += [column >= "a"]
    return st.sampled_from(predicates)


def names_of(schema: dict[str, DType]) -> st.SearchStrategy[list[str]]:
    return st.lists(st.sampled_from(list(schema)), unique=True)


@given(st.data())
def test_generated_projections_match_eager(data: st.DataObject) -> None:
    schema: dict[str, DType] = {"a": Int64, "f": Float64, "g": Boolean, "s": String}
    height = data.draw(st.integers(0, 6))
    df = DataFrame(
        {name: data.draw(values(dtype, height)) for name, dtype in schema.items()}, schema=schema
    )
    flags = data.draw(st.tuples(*[st.booleans()] * 3))
    rename = {"a": "f", "f": "a"} if flags[0] else {"a": "x"}
    renamed = {rename.get(name, name): dtype for name, dtype in schema.items()}
    predicates = data.draw(st.lists(safe_filters(renamed), min_size=1, max_size=3))
    keys = data.draw(names_of(renamed).filter(bool))
    final = data.draw(names_of(renamed))

    def build(frame: Frame) -> Frame:
        frame = frame.select(*(col(n).alias(rename.get(n, n)) for n in schema))
        if flags[1]:
            frame = frame.with_columns(
                col("g").is_null().alias("new"), col("s").shift(1).alias("later")
            )
        for predicate in predicates:
            frame = frame.filter(predicate)
        frame = frame.sort(keys, descending=flags[2])
        return frame.select(*final)

    assert_agreement(build, df)
    text = optimized(build(df.lazy()))
    if flags[1]:
        assert text.index("FILTER") < text.index("WITH_COLUMNS")
        return
    used = set(final).union(keys, *map(referenced_columns, predicates))
    names = [name for name in schema if rename.get(name, name) in used]
    below = [line.strip() for line in text.partition("FILTER")[2].splitlines()[1:]]
    assert below[:-1] == ([f"SELECT {names!r}"] if len(names) < len(schema) else [])
    assert below[-1].startswith("SOURCE")


@given(st.data())
def test_generated_join_pushdown_matches_eager(data: st.DataObject) -> None:
    left_schema: dict[str, DType] = {"k": Int64, "q": Float64, "v": Int64, "g": Boolean}
    right_schema: dict[str, DType] = {"v": Int64, "q": Float64, "k": Int64, "w": Float64}
    if data.draw(st.booleans()):
        right_schema["t"] = String
    key_values: dict[DType, list[CellValue]] = {
        Int64: [0, 1, None],
        Float64: [nan, -0.0, 0.0, 1.0, None],
        Boolean: [True, False, None],
        String: ["", "a", None],
    }

    def frame_of(schema: dict[str, DType]) -> DataFrame:
        height = data.draw(st.integers(0, 6))
        return DataFrame(
            {
                name: data.draw(
                    st.lists(st.sampled_from(key_values[dtype]), min_size=height, max_size=height)
                )
                for name, dtype in schema.items()
            },
            schema=schema,
        )

    left, right = frame_of(left_schema), frame_of(right_schema)
    keys = data.draw(st.sampled_from([["k"], ["q"], ["k", "q"], ["q", "k", "v"]]))
    how: JoinMode = data.draw(st.sampled_from(["inner", "left"]))
    payload = {
        name + "_r" if name in left_schema else name: dtype
        for name, dtype in right_schema.items()
        if name not in keys
    }
    from_left = data.draw(st.lists(safe_filters(left_schema), max_size=2))
    from_right = data.draw(st.lists(safe_filters(payload), min_size=1, max_size=2))
    final = data.draw(names_of(left_schema | payload))

    def build(frame: Frame) -> Frame:
        frame = frame.join(right, on=keys, how=how, suffix="_r")
        for predicate in from_left + from_right:
            frame = frame.filter(predicate)
        return frame.select(*final)

    assert_agreement(build, left)
    query = build(left.lazy())
    above = optimized(query).partition("JOIN")[0]
    right_used = any(map(referenced_columns, from_right))
    if "t" in right_schema:
        assert "FILTER" in above
    elif how == "inner":
        assert "FILTER" not in above
    elif right_used:
        assert "FILTER" in above
    if how == "left" and "t" not in right_schema:
        assert "FILTER" not in optimized(query).partition("RIGHT: ")[2]
