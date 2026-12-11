from collections.abc import Callable
from dataclasses import FrozenInstanceError, dataclass, field
from enum import StrEnum
from functools import partial
from math import inf, nan
from typing import Any, cast

import pytest
from helpers import assert_fails, assert_frame_consistent
from hypothesis import given
from hypothesis import strategies as st
from strategies import frame_inputs, frame_snapshot, make_frame, scalar_bits, values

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
    LazyGroupBy,
    SchemaError,
    ShapeError,
    String,
    col,
    lit,
)
from miniframe.dtype import INT64_MAX
from miniframe.lazy import plan
from miniframe.lazy.explain import explain
from miniframe.lazy.optimizer import optimize_plan
from miniframe.ops.join import JoinMode

type Frame = Any
type Pipeline = Callable[[Frame], Frame]

SCHEMA = {"k": String, "i": Int64, "f": Float64, "b": Boolean, "c": Categorical}
DATA: dict[str, list[CellValue]] = {
    "k": ["x", "y", None, "x", "y", "x"],
    "i": [3, None, 1, 3, -2, 5],
    "f": [0.0, -0.0, nan, None, inf, -0.0],
    "b": [True, False, None, True, None, False],
    "c": ["u", "v", "u", None, "w", "u"],
}
DF = DataFrame(DATA, schema=SCHEMA)
SIDE = DataFrame({"k": ["y", "x", "z", None, "x"], "n": [1, 3, 3, 4, 5], "i": [10, 20, 30, 40, 50]})


def contents(df: DataFrame) -> tuple[object, ...]:
    rows = [tuple(map(scalar_bits, row)) for row in df.rows()]
    return df.shape, list(df.schema.items()), rows


def assert_equivalent(build: Pipeline, df: DataFrame) -> DataFrame:
    before = frame_snapshot(df)
    expected = build(df)
    query = build(df.lazy())
    assert isinstance(query, LazyFrame)
    for optimize in (False, True):
        result = query.collect(optimize=optimize)
        assert contents(result) == contents(expected)
        assert_frame_consistent(result)
    once = optimize_plan(query._plan)
    assert explain(optimize_plan(once)) == explain(once)
    assert frame_snapshot(df) == before
    return expected


TRANSFORMATIONS: list[Any] = [
    pytest.param(lambda f: f.select("f", (col("i") * 2).alias("d"), "k"), id="select"),
    pytest.param(lambda f: f.select(), id="select-nothing"),
    pytest.param(lambda f: f.select(lit(1).alias("one"), col("i").sum()), id="select-scalars"),
    pytest.param(
        lambda f: f.with_columns(col("i").fill_null(0), (col("f") / 2.0).alias("h")),
        id="with-columns",
    ),
    pytest.param(lambda f: f.filter((col("i") > 0) | col("b")), id="filter"),
    pytest.param(lambda f: f.filter(lit(False)), id="filter-all"),
    pytest.param(lambda f: f.sort("f"), id="sort-name"),
    pytest.param(lambda f: f.sort(-col("i"), nulls_last=True), id="sort-expression"),
    pytest.param(
        lambda f: f.sort(["k", col("f")], descending=[True, False], nulls_last=(False, True)),
        id="sort-keys",
    ),
    pytest.param(lambda f: f.group_by("k").agg(), id="group-keys"),
    pytest.param(
        lambda f: f.group_by("k", col("b").is_null().alias("missing")).agg(
            col("i").sum().alias("total"),
            (col("i") - col("i").mean()).max().alias("centered"),
            col("c").first(),
        ),
        id="group-aggregate",
    ),
    pytest.param(lambda f: f.drop("f", "k"), id="drop"),
    pytest.param(lambda f: f.drop(*SCHEMA), id="drop-all"),
    pytest.param(lambda f: f.rename({"i": "f", "f": "i"}), id="rename-swap"),
    pytest.param(lambda f: f.rename({"k": ""}), id="rename-empty"),
    pytest.param(lambda f: f.head(), id="head-default"),
    pytest.param(lambda f: f.head(2), id="head"),
    pytest.param(lambda f: f.tail(), id="tail-default"),
    pytest.param(lambda f: f.tail(2), id="tail"),
    pytest.param(lambda f: f.head(0), id="head-zero"),
    pytest.param(lambda f: f.unique(), id="unique"),
    pytest.param(lambda f: f.unique(["f"]), id="unique-subset"),
    pytest.param(lambda f: f.unique([]), id="unique-empty-subset"),
    pytest.param(lambda f: f.drop_nulls(), id="drop-nulls"),
    pytest.param(lambda f: f.drop_nulls(("k", "c")), id="drop-nulls-subset"),
    pytest.param(
        lambda f: f.with_columns(
            col("i").sum().over("k").alias("total"),
            col("i").cum_sum().over("k").alias("running"),
            col("f").rank().over(col("b")).alias("rank"),
            col("i").shift(1).rolling_max(2, 1).alias("previous"),
        ),
        id="windows",
    ),
    pytest.param(
        lambda f: (
            f.filter(col("i").is_not_null())
            .with_columns((col("i") * 2).alias("d"))
            .sort("d", descending=True)
            .unique(["k"])
            .rename({"d": "e"})
            .select("e", "k", "f")
            .head(2)
        ),
        id="mixed-pipeline",
    ),
]


@pytest.mark.parametrize("build", TRANSFORMATIONS)
@pytest.mark.parametrize(
    "df", [DF, DataFrame(schema=SCHEMA), DF.head(1)], ids=["rows", "header-only", "one-row"]
)
def test_transformations_match_eager(build: Pipeline, df: DataFrame) -> None:
    assert_equivalent(build, df)


def test_pipeline_matches_independent_expectation() -> None:
    query = (
        DF.lazy()
        .filter(col("i") > 0)
        .with_columns((col("i") * 2).alias("d"))
        .group_by("k")
        .agg(col("d").sum(), col("f").first())
        .sort("k", nulls_last=True)
    )
    result = query.collect(optimize=False)
    assert result.schema == {"k": String, "d": Int64, "f": Float64}
    assert list(map(scalar_bits, result["f"].to_list())) == list(map(scalar_bits, [0.0, nan]))
    assert result.select("k", "d").rows() == [("x", 22), (None, 2)]


def test_signed_zeros_and_nans_survive() -> None:
    result = DF.lazy().select("f").collect()
    assert list(map(scalar_bits, result["f"].to_list())) == list(map(scalar_bits, DATA["f"]))


@pytest.mark.parametrize("how", ["inner", "left", "right", "full"])
@pytest.mark.parametrize("wrap", [False, True], ids=["eager-operand", "lazy-operand"])
def test_joins_match_eager(how: JoinMode, wrap: bool) -> None:
    right = SIDE.lazy() if wrap else SIDE
    specifications: list[dict[str, Any]] = [
        {"on": "k"},
        {"on": ["k", "i"]},
        {"left_on": ("k", "i"), "right_on": ["k", "n"], "suffix": "_r"},
    ]
    for keys in specifications:
        expected = DF.join(SIDE, **keys, how=how)
        query = DF.lazy().join(right, **keys, how=how)
        for optimize in (False, True):
            assert contents(query.collect(optimize=optimize)) == contents(expected)


def test_self_join_and_shared_subplans() -> None:
    base = DF.lazy().filter(col("i").is_not_null())
    eager = DF.filter(col("i").is_not_null())
    joined = base.join(base.select("k", "i"), on="k", how="full")
    assert contents(joined.collect()) == contents(
        eager.join(eager.select("k", "i"), on="k", how="full")
    )
    assert contents(base.join(base, on="i").collect()) == contents(eager.join(eager, on="i"))


def test_vstack_matches_eager() -> None:
    for wrap in (False, True):
        other = DF.tail(2).lazy() if wrap else DF.tail(2)
        query = DF.lazy().head(1).vstack(other)
        assert contents(query.collect()) == contents(DF.head(1).vstack(DF.tail(2)))


def test_zero_column_frame_keeps_its_height_when_collected() -> None:
    empty = DF.select()
    assert empty.shape == (6, 0)
    assert empty.lazy().collect().shape == (6, 0)


def test_zero_column_frames_stack_their_heights() -> None:
    empty = DF.select()
    assert empty.lazy().head(4).vstack(empty).collect().shape == (10, 0)


def test_literal_column_takes_the_height_of_a_zero_column_frame() -> None:
    query = DF.select().lazy().with_columns(lit(1).alias("one"))
    assert query.collect().rows() == [(1,)] * 6


def test_empty_frame_collects_to_an_empty_frame() -> None:
    assert DataFrame().lazy().collect().shape == (0, 0)


@pytest.mark.parametrize(
    ("build", "height"),
    [
        pytest.param(lambda f: f.select(), 6, id="select"),
        pytest.param(lambda f: f.drop(*SCHEMA), 6, id="drop-all"),
        pytest.param(lambda f: f.with_columns((col("i") * 2).alias("d")).select(), 6, id="pruned"),
        pytest.param(lambda f: f.filter(col("i") > 1).select(), 3, id="filtered"),
        pytest.param(lambda f: f.select().select().tail(2), 2, id="repeated"),
        pytest.param(lambda f: f.head(0).select(), 0, id="typed-empty"),
    ],
)
def test_zero_column_results_keep_their_height_in_every_mode(build: Pipeline, height: int) -> None:
    before = frame_snapshot(DF)
    assert build(DF).shape == (height, 0)
    query = build(DF.lazy())
    for optimize in (False, True):
        result = query.collect(optimize=optimize)
        assert (result.shape, result.rows()) == ((height, 0), [()] * height)
    assert frame_snapshot(DF) == before


@pytest.mark.parametrize(
    ("build", "schema"),
    [
        pytest.param(
            lambda f: f.select("k", (col("i") * 2).alias("d")),
            {"k": String, "d": Int64},
            id="projection",
        ),
        pytest.param(
            lambda f: f.group_by("k").agg(col("f").mean().alias("m"), col("i").len().alias("n")),
            {"k": String, "m": Float64, "n": Int64},
            id="grouped",
        ),
        pytest.param(
            lambda f: f.select(
                col("i").cum_sum().alias("c"),
                col("f").rank("average").over("k").alias("r"),
                col("i").rolling_mean(2, 1).alias("w"),
            ),
            {"c": Int64, "r": Float64, "w": Float64},
            id="windows",
        ),
    ],
)
@pytest.mark.parametrize("source", [DF, DF.head(0)], ids=["rows", "empty"])
def test_collected_frames_give_the_schema_of_a_lazy_query(
    build: Pipeline, schema: dict[str, DType], source: DataFrame
) -> None:
    query = build(source.lazy())
    for optimize in (False, True):
        result = query.collect(optimize=optimize)
        assert (result.schema, result.columns) == (schema, list(schema))


def test_lazy_frames_do_not_claim_a_schema_before_collection() -> None:
    query = DF.lazy().select((col("k") + 1).alias("bad"))
    assert not hasattr(query, "schema") and not hasattr(query, "columns")
    for optimize in (False, True):
        assert_fails(
            partial(query.collect, optimize=optimize),
            SchemaError,
            "expected numeric dtype, got String",
            DF,
        )


def test_public_types_and_source_identity() -> None:
    query = DF.lazy()
    assert type(query) is LazyFrame
    assert type(query.group_by("k")) is LazyGroupBy
    assert query.collect() is DF
    with pytest.raises(TypeError, match="^frame must be a DataFrame$"):
        LazyFrame(cast(DataFrame, query))


DEFERRED_ERRORS: list[Any] = [
    pytest.param(
        lambda f: f.select("missing"),
        ColumnNotFoundError,
        "column not found: 'missing'",
        id="select-missing",
    ),
    pytest.param(
        lambda f: f.select("i", "i"),
        SchemaError,
        "duplicate output name: 'i'",
        id="select-duplicate",
    ),
    pytest.param(
        lambda f: f.select(lit(None).alias("n")),
        SchemaError,
        "an untyped null needs a dtype to broadcast",
        id="untyped-null-projection",
    ),
    pytest.param(
        lambda f: f.with_columns(col("missing") + 1),
        ColumnNotFoundError,
        "column not found: 'missing'",
        id="with-columns-missing-reference",
    ),
    pytest.param(
        lambda f: f.with_columns(col("i") + INT64_MAX),
        ComputeError,
        "Int64 overflow",
        id="with-columns-overflow",
    ),
    pytest.param(
        lambda f: f.select(col("k").cast(Int64)),
        ComputeError,
        "String to Int64 at position 0: expected a decimal integer",
        id="invalid-text-cast",
    ),
    pytest.param(
        lambda f: f.select(col("k") + 1),
        SchemaError,
        "expected numeric dtype, got String",
        id="text-addition",
    ),
    pytest.param(
        lambda f: f.filter(col("i")),
        SchemaError,
        "filter predicate must be Boolean",
        id="nonboolean-filter",
    ),
    pytest.param(
        lambda f: f.filter(col("missing")),
        ColumnNotFoundError,
        "column not found: 'missing'",
        id="missing-filter",
    ),
    pytest.param(
        lambda f: f.sort("missing"),
        ColumnNotFoundError,
        "column not found: 'missing'",
        id="missing-sort",
    ),
    pytest.param(
        lambda f: f.sort([]), ValueError, "at least one sort key is required", id="empty-sort-keys"
    ),
    pytest.param(
        lambda f: f.sort("i", descending=[True, False]),
        ShapeError,
        "descending requires one flag per sort key",
        id="sort-flag-count",
    ),
    pytest.param(
        lambda f: f.sort("i", nulls_last=[1]),
        TypeError,
        "nulls_last flags must be bools",
        id="sort-nonboolean-flag",
    ),
    pytest.param(
        lambda f: f.group_by("missing").agg(),
        ColumnNotFoundError,
        "column not found: 'missing'",
        id="missing-grouping-key",
    ),
    pytest.param(
        lambda f: f.group_by("k").agg(col("i")),
        ShapeError,
        "expected an aggregate at the root of the expression",
        id="nonaggregate-root",
    ),
    pytest.param(
        lambda f: f.group_by("k").agg(col("i").sum().alias("k")),
        SchemaError,
        "duplicate output name: 'k'",
        id="aggregate-alias-shadows-key",
    ),
    pytest.param(
        lambda f: f.group_by("k").agg(col("k").sum()),
        SchemaError,
        "duplicate output name: 'k'",
        id="aggregate-name-shadows-key",
    ),
    pytest.param(
        lambda f: f.join(SIDE, on="b"),
        ColumnNotFoundError,
        "column not found: 'b'",
        id="missing-shared-join-key",
    ),
    pytest.param(
        lambda f: f.join(SIDE, left_on="k", right_on="n"),
        SchemaError,
        "corresponding join keys must have identical dtypes",
        id="join-dtype-mismatch",
    ),
    pytest.param(
        lambda f: f.join(SIDE),
        SchemaError,
        "specify either on or both left_on and right_on",
        id="missing-join-keys",
    ),
    pytest.param(
        lambda f: f.join(SIDE, on=[]),
        SchemaError,
        "join keys must be nonempty and unique on each side",
        id="empty-join-keys",
    ),
    pytest.param(
        lambda f: f.join(SIDE, on=[1]),
        TypeError,
        "join key names must be strings",
        id="nonstring-join-key",
    ),
    pytest.param(
        lambda f: f.join(SIDE, on="k", how="cross"),
        ValueError,
        "unsupported join mode: 'cross'",
        id="unsupported-join-mode",
    ),
    pytest.param(
        lambda f: f.join(SIDE, on="k", suffix=1),
        TypeError,
        "suffix must be a string",
        id="nonstring-suffix",
    ),
    pytest.param(
        lambda f: f.join(SIDE, on="k", suffix=""),
        SchemaError,
        "duplicate join output name: 'i'",
        id="suffix-collision",
    ),
    pytest.param(
        lambda f: f.drop("missing"),
        ColumnNotFoundError,
        "column not found: 'missing'",
        id="missing-drop-name",
    ),
    pytest.param(
        lambda f: f.drop("i", "i"),
        SchemaError,
        "duplicate drop name: 'i'",
        id="duplicate-drop-name",
    ),
    pytest.param(
        lambda f: f.drop(1), SchemaError, "column name must be a string", id="nonstring-drop-name"
    ),
    pytest.param(
        lambda f: f.rename({"missing": "x"}),
        ColumnNotFoundError,
        "column not found: 'missing'",
        id="missing-rename-source",
    ),
    pytest.param(
        lambda f: f.rename({"i": "f"}),
        SchemaError,
        "renaming produces duplicate column names",
        id="rename-collision",
    ),
    pytest.param(
        lambda f: f.rename({"i": 1}),
        SchemaError,
        "column name must be a string",
        id="nonstring-rename-target",
    ),
    pytest.param(
        lambda f: f.unique(["missing"]),
        ColumnNotFoundError,
        "column not found: 'missing'",
        id="missing-unique-subset",
    ),
    pytest.param(
        lambda f: f.drop_nulls([1]),
        SchemaError,
        "column name must be a string",
        id="nonstring-drop-nulls-subset",
    ),
    pytest.param(
        lambda f: f.vstack(SIDE),
        SchemaError,
        "vstack requires matching ordered schemas",
        id="vstack-incompatible-schema",
    ),
]


@pytest.mark.parametrize(("build", "error", "message"), DEFERRED_ERRORS)
def test_errors_are_deferred_and_match_eager(
    build: Pipeline, error: type[Exception], message: str
) -> None:
    before = frame_snapshot(DF)
    assert_fails(lambda: build(DF), error, message, DF, SIDE)
    query = build(DF.lazy())
    description = query.explain()
    for optimize in (False, True, False):
        assert_fails(partial(query.collect, optimize=optimize), error, message, DF, SIDE)
    assert query.explain() == description
    assert frame_snapshot(DF) == before


class EnumName(StrEnum):
    A = "a"


class TextName(str):
    pass


class UnhashableName(str):
    __hash__: Any = None


BAD_NAME = (SchemaError, "column name must be a string")
BAD_CAST = (ComputeError, "String to Int64 at position 0: expected a decimal integer")
NAME_SCHEMA = {"a": Int64, "b": Int64, "s": String}
NAME_FRAME = DataFrame({"a": [1, 2], "b": [2, None], "s": ["oops", "2"]}, schema=NAME_SCHEMA)
NAME_SIDE = DataFrame({"a": [1, 2], "b": [4, None]}, schema={"a": Int64, "b": Int64})


def assert_deferred_name_error(
    build: Pipeline, source: DataFrame, error: type[Exception], message: str, *other: DataFrame
) -> None:
    assert_fails(lambda: build(source), error, message, source, *other)
    query = build(source.lazy())
    original = query.explain(optimize=False)
    for optimize in (False, True, True):
        assert_fails(partial(query.collect, optimize=optimize), error, message, source, *other)
    assert query.explain(optimize=False) == original
    assert query.explain(optimize=True)


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(lambda f: f.drop(["a", "s"]), id="drop-list"),
        pytest.param(lambda f: f.drop({"a"}), id="drop-set"),
        pytest.param(lambda f: f.rename({"a": ["b"]}), id="rename-list-target"),
        pytest.param(lambda f: f.drop([]).select("a"), id="drop-before-projection"),
        pytest.param(lambda f: f.rename({"a": []}).select("a"), id="rename-before-projection"),
        pytest.param(lambda f: f.unique([[]]).select("a"), id="unique-before-projection"),
        pytest.param(lambda f: f.drop_nulls([[]]).select("a"), id="drop-nulls-before-projection"),
    ],
)
def test_unhashable_column_names_are_checked_at_collection(build: Pipeline) -> None:
    assert_deferred_name_error(build, NAME_FRAME, *BAD_NAME)


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(lambda f: f.drop([]).select("a"), id="drop"),
        pytest.param(lambda f: f.rename({"a": []}).select("a"), id="rename"),
        pytest.param(lambda f: f.unique([[]]).select("a"), id="unique"),
        pytest.param(lambda f: f.drop_nulls([[]]).select("a"), id="drop-nulls"),
        pytest.param(lambda f: f.select(EnumName.A), id="select-enum"),
        pytest.param(lambda f: f.with_columns(EnumName.A), id="with-columns-enum"),
        pytest.param(
            lambda f: f.group_by(EnumName.A).agg(col("a").sum().alias("total")),
            id="group-by-enum",
        ),
    ],
)
def test_invalid_column_names_do_not_hide_a_failed_cast(build: Pipeline) -> None:
    source = DataFrame({"a": ["oops"]})
    assert_deferred_name_error(lambda f: build(f.select(col("a").cast(Int64))), source, *BAD_CAST)


NAME_OPERATIONS: dict[str, Callable[[Frame, Any], Frame]] = {
    "drop": lambda f, n: f.drop("b", n),
    "rename": lambda f, n: f.rename({"b": n}),
    "unique": lambda f, n: f.unique(["b", n]),
    "drop_nulls": lambda f, n: f.drop_nulls(["b", n]),
    "join": lambda f, n: f.join(NAME_SIDE, left_on=["a", n], right_on=["a", "b"]),
}

INVALID_NAMES = [
    pytest.param([], id="list"),
    pytest.param(set(), id="set"),
    pytest.param({}, id="dict"),
    pytest.param(1, id="int"),
    pytest.param(1.25, id="float"),
    pytest.param(True, id="bool"),
    pytest.param(None, id="none"),
    pytest.param(b"a", id="bytes"),
    pytest.param(Expr(), id="expression-in-name-slot"),
    pytest.param(EnumName.A, id="enum"),
    pytest.param(TextName("a"), id="subclass"),
    pytest.param(UnhashableName("a"), id="unhashable-subclass"),
]


@pytest.mark.parametrize("name", INVALID_NAMES)
@pytest.mark.parametrize("operation", NAME_OPERATIONS)
def test_later_projection_preserves_invalid_name_elements(operation: str, name: object) -> None:
    error = (TypeError, "join key names must be strings") if operation == "join" else BAD_NAME
    assert_deferred_name_error(
        lambda f: NAME_OPERATIONS[operation](f, name).select("a"), NAME_FRAME, *error, NAME_SIDE
    )


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(lambda f: f.select("b", "a", "s").drop({}), id="drop-after-select"),
        pytest.param(lambda f: f.filter(col("a") > 0).rename({"b": {}}), id="rename-after-filter"),
        pytest.param(
            lambda f: f.with_columns(col("b").alias("c")).unique([{"c"}]),
            id="unique-after-with-columns",
        ),
        pytest.param(
            lambda f: f.with_columns(col("b").alias("c")).drop_nulls([{"c": 1}]),
            id="drop-nulls-after-with-columns",
        ),
    ],
)
def test_invalid_names_are_deferred_after_valid_prefixes(build: Pipeline) -> None:
    assert_deferred_name_error(lambda f: build(f).select("a"), NAME_FRAME, *BAD_NAME)


@pytest.mark.parametrize(
    "name",
    [
        pytest.param(1, id="int"),
        pytest.param(True, id="bool"),
        pytest.param(1.25, id="float"),
        pytest.param(None, id="none"),
        pytest.param(b"a", id="bytes"),
        pytest.param(EnumName.A, id="enum"),
        pytest.param(TextName("a"), id="subclass"),
    ],
)
def test_rename_validates_mapping_keys_at_collection(name: Any) -> None:
    assert_deferred_name_error(lambda f: f.rename({name: "x"}).select("a"), NAME_FRAME, *BAD_NAME)


def test_rename_does_not_rehash_an_invalid_mapping_key(monkeypatch: pytest.MonkeyPatch) -> None:
    class MappingKey(str):
        pass

    mapping = {MappingKey("b"): "x"}

    def unexpected_hash(self: MappingKey) -> int:
        pytest.fail("invalid rename source was hashed")

    monkeypatch.setattr(MappingKey, "__hash__", unexpected_hash)
    assert_deferred_name_error(lambda f: f.rename(mapping).select("a"), NAME_FRAME, *BAD_NAME)


SUBCLASS_OPERATIONS: list[tuple[str, Callable[[Frame, str], Frame]]] = [
    ("select", lambda f, n: f.select("a", n).select("a")),
    ("with-columns", lambda f, n: f.with_columns(n).select("a")),
    ("sort", lambda f, n: f.sort(["b", n]).select("a")),
    ("group-by", lambda f, n: f.group_by("b", n).agg(col("a").sum().alias("total")).select("b")),
]


@pytest.mark.parametrize(
    "operation", [pytest.param(build, id=name) for name, build in SUBCLASS_OPERATIONS]
)
@pytest.mark.parametrize(
    "name",
    [
        pytest.param(EnumName.A, id="enum"),
        pytest.param(TextName("a"), id="subclass"),
        pytest.param(UnhashableName("a"), id="unhashable-subclass"),
    ],
)
def test_string_subclass_operands_are_deferred(
    operation: Callable[[Frame, str], Frame], name: str
) -> None:
    assert_deferred_name_error(lambda f: operation(f, name), NAME_FRAME.head(0), *BAD_NAME)


@pytest.mark.parametrize(
    ("build", "error", "message"),
    [
        pytest.param(
            lambda f: (
                f.with_columns((col("a") + INT64_MAX).alias("overflow"))
                .sort(UnhashableName("a"))
                .select("a")
            ),
            ComputeError,
            "Int64 overflow",
            id="overflow-before-sort",
        ),
        pytest.param(
            lambda f: f.with_columns(col("missing")).with_columns(UnhashableName("a")).select("b"),
            ColumnNotFoundError,
            "column not found: 'missing'",
            id="schema-error-before-with-columns",
        ),
        pytest.param(
            lambda f: f.select(
                (col("a") + INT64_MAX).alias("overflow"), UnhashableName("b")
            ).select("b"),
            ComputeError,
            "Int64 overflow",
            id="unused-failing-expression-before-invalid-select-name",
        ),
        pytest.param(
            lambda f: f.drop("b", "b", []),
            SchemaError,
            "duplicate drop name: 'b'",
            id="duplicate-drop-before-invalid-name",
        ),
        pytest.param(
            lambda f: f.rename({"absent": [], TextName("a"): "x"}),
            ColumnNotFoundError,
            "column not found: 'absent'",
            id="unknown-rename-source-before-invalid-name",
        ),
        pytest.param(
            lambda f: (
                f.with_columns(col("s").cast(Int64))
                .join(NAME_SIDE, on=[UnhashableName("a")])
                .select("a")
            ),
            ComputeError,
            "String to Int64 at position 0: expected a decimal integer",
            id="left-cast-before-invalid-join-key",
        ),
        pytest.param(
            lambda f: (
                f.join(
                    NAME_SIDE.lazy().drop(UnhashableName("b"))
                    if isinstance(f, LazyFrame)
                    else NAME_SIDE.drop(UnhashableName("b")),
                    on="a",
                )
                .filter(col("a") > 0)
                .select("a")
            ),
            SchemaError,
            "column name must be a string",
            id="right-name-before-join-and-filter",
        ),
    ],
)
def test_invalid_name_metadata_preserves_first_error(
    build: Pipeline, error: type[Exception], message: str
) -> None:
    assert_deferred_name_error(build, NAME_FRAME, error, message, NAME_SIDE)


def test_failed_left_input_precedes_invalid_right_branch_metadata() -> None:
    left = NAME_FRAME.lazy().with_columns(col("missing"))
    right = NAME_OPERATIONS["rename"](NAME_SIDE.lazy(), {})
    assert_fails(
        lambda: NAME_FRAME.with_columns(col("missing")),
        ColumnNotFoundError,
        "column not found: 'missing'",
        NAME_FRAME,
        NAME_SIDE,
    )
    query = left.vstack(right)
    for optimize in (False, True):
        assert_fails(
            partial(query.collect, optimize=optimize),
            ColumnNotFoundError,
            "column not found: 'missing'",
            NAME_FRAME,
            NAME_SIDE,
        )
    assert query.explain()


@pytest.mark.parametrize(
    ("build", "message"),
    [
        pytest.param(lambda f: f.unique("a"), "expected a sequence", id="bare-subset"),
        pytest.param(lambda f: f.drop_nulls({"a"}), "expected a sequence", id="unordered-subset"),
        pytest.param(
            lambda f: f.with_columns({}),
            "expected an expression built with col() or lit()",
            id="invalid-expression",
        ),
        pytest.param(
            lambda f: f.group_by(["a"]).agg(col("a").sum()),
            "grouping keys must be strings or expressions",
            id="invalid-group-key",
        ),
        pytest.param(
            lambda f: f.join(NAME_SIDE, on=b"a"),
            "join keys must be a name or sequence of names",
            id="bytes-join-container",
        ),
    ],
)
def test_invalid_outer_name_arguments_fail_when_building(build: Pipeline, message: str) -> None:
    assert_fails(lambda: build(NAME_FRAME.lazy()), TypeError, message, NAME_FRAME, NAME_SIDE)


NAME_PREFIXES: tuple[Pipeline, ...] = (
    lambda f: f.select("s", "a", "b", "f"),
    lambda f: f.filter(col("b").is_not_null()).filter(col("a").is_not_null()),
    lambda f: f.with_columns((lit(2) + 3).alias("constant")),
    lambda f: f.with_columns(col("s").cast(Int64).alias("parsed")),
    lambda f: f.with_columns((col("a") + INT64_MAX).alias("overflow")),
    lambda f: f.with_columns(col("missing")),
)
NAME_SUFFIXES: tuple[Pipeline, ...] = (
    lambda f: f,
    lambda f: f.filter(col("a").is_not_null()).select("f", "a"),
    lambda f: f.select("missing"),
    lambda f: f.drop({}),
)


@given(
    rows=st.lists(
        st.tuples(
            st.sampled_from([None, -1, 0, 1]),
            st.sampled_from([None, 2, 3]),
            st.sampled_from([None, "2", "oops"]),
            st.sampled_from([None, -0.0, 0.0, nan, inf, -1.5]),
        ),
        max_size=5,
    ),
    operation=st.sampled_from(tuple(NAME_OPERATIONS)),
    prefix=st.integers(0, len(NAME_PREFIXES) - 1),
    suffix=st.integers(0, len(NAME_SUFFIXES) - 1),
    data=st.data(),
)
def test_generated_name_metadata_plans_match_eager(
    rows: list[tuple[int | None, int | None, str | None, float | None]],
    operation: str,
    prefix: int,
    suffix: int,
    data: st.DataObject,
) -> None:
    schema = NAME_SCHEMA | {"f": Float64}
    columns = dict(zip(schema, zip(*rows, strict=True), strict=True)) if rows else {}
    source = DataFrame(columns, schema=schema)
    valid_name = "a" if operation in ("drop", "unique", "drop_nulls") else "b"
    if operation == "rename":
        valid_name = "new"
    name = data.draw(
        st.sampled_from([valid_name, "missing", [], {}, EnumName.A, UnhashableName("a")]),
        label="name",
    )

    def build(frame: Frame) -> Frame:
        transformed = NAME_OPERATIONS[operation](NAME_PREFIXES[prefix](frame), name)
        return NAME_SUFFIXES[suffix](transformed)

    before = frame_snapshot(source), frame_snapshot(NAME_SIDE)
    query = build(source.lazy())
    try:
        eager = build(source)
    except (SchemaError, ComputeError, TypeError) as error:
        for optimize in (False, True):
            assert_fails(
                partial(query.collect, optimize=optimize),
                type(error),
                str(error),
                source,
                NAME_SIDE,
            )
    else:
        for optimize in (False, True):
            assert contents(query.collect(optimize=optimize)) == contents(eager)
    assert query.explain(optimize=True)
    assert (frame_snapshot(source), frame_snapshot(NAME_SIDE)) == before


def test_explain_does_not_run_name_hooks_or_source_operations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class InvalidName(str):
        def __repr__(self) -> str:
            pytest.fail("invalid name was formatted by user code")

        def __hash__(self) -> int:
            pytest.fail("invalid name was hashed")

        def __eq__(self, other: object) -> bool:
            pytest.fail("invalid name was compared")

    def unexpected_operation(*args: object, **kwargs: object) -> None:
        pytest.fail("planning executed an eager DataFrame operation")

    for method in ("select", "with_columns", "filter"):
        monkeypatch.setattr(DataFrame, method, unexpected_operation)
    source = NAME_FRAME.lazy().with_columns((lit(2) + 3).alias("constant"))
    sibling = source.select("constant")
    query = source.select(InvalidName("a")).filter(col("a") > 0)
    before = frame_snapshot(NAME_FRAME)
    sibling_before = sibling.explain(optimize=False)
    original = query.explain(optimize=False)
    assert "lit(5)" in query.explain(optimize=True)
    assert query.explain(optimize=False) == original
    assert sibling.explain(optimize=False) == sibling_before
    assert frame_snapshot(NAME_FRAME) == before


CONSTRUCTION_ERRORS: list[Any] = [
    pytest.param(
        lambda f: f.select(1),
        TypeError,
        "expected an expression built with col() or lit()",
        id="integer-select",
    ),
    pytest.param(
        lambda f: f.select(Expr()),
        TypeError,
        "expected an expression built with col() or lit()",
        id="base-expr-select",
    ),
    pytest.param(
        lambda f: f.select(Expr() + 1),
        TypeError,
        "expected an expression built with col() or lit()",
        id="invalid-child-expr",
    ),
    pytest.param(
        lambda f: f.with_columns(None),
        TypeError,
        "expected an expression built with col() or lit()",
        id="none-with-columns",
    ),
    pytest.param(
        lambda f: f.filter("i"),
        TypeError,
        "expected an expression built with col() or lit()",
        id="string-filter",
    ),
    pytest.param(lambda f: f.sort({"i"}), TypeError, "expected a sequence", id="set-sort-keys"),
    pytest.param(
        lambda f: f.sort([1]),
        TypeError,
        "expected an expression built with col() or lit()",
        id="integer-sort-key",
    ),
    pytest.param(
        lambda f: f.sort("i", descending=1),
        TypeError,
        "descending must be a bool or a sequence of bools",
        id="integer-sort-direction",
    ),
    pytest.param(
        lambda f: f.sort("i", nulls_last="yes"),
        TypeError,
        "nulls_last must be a bool or a sequence of bools",
        id="string-null-sort-direction",
    ),
    pytest.param(
        lambda f: f.sort("i", descending={True}),
        TypeError,
        "descending must be a bool or a sequence of bools",
        id="unordered-sort-direction-set",
    ),
    pytest.param(
        lambda f: f.sort("i", nulls_last=frozenset({False})),
        TypeError,
        "nulls_last must be a bool or a sequence of bools",
        id="unordered-null-placement-set",
    ),
    pytest.param(
        lambda f: f.group_by(),
        ValueError,
        "at least one grouping key is required",
        id="empty-grouping-keys",
    ),
    pytest.param(
        lambda f: f.group_by(1),
        TypeError,
        "grouping keys must be strings or expressions",
        id="integer-grouping-key",
    ),
    pytest.param(
        lambda f: f.group_by("k").agg("i"),
        TypeError,
        "expected an aggregate expression",
        id="string-aggregate",
    ),
    pytest.param(
        lambda f: f.join(SIDE, on={"k"}),
        TypeError,
        "join keys must be a name or sequence of names",
        id="set-shared-join-key",
    ),
    pytest.param(
        lambda f: f.join(SIDE, left_on="k", right_on=b"k"),
        TypeError,
        "join keys must be a name or sequence of names",
        id="bytes-right-join-key",
    ),
    pytest.param(
        lambda f: f.rename([("i", "j")]),
        TypeError,
        "rename requires a mapping",
        id="rename-nonmapping",
    ),
    pytest.param(lambda f: f.head(-1), ValueError, "n must be nonnegative", id="negative-head"),
    pytest.param(lambda f: f.head(True), TypeError, "n must be an int", id="boolean-head"),
    pytest.param(lambda f: f.tail("1"), TypeError, "n must be an int", id="string-tail"),
    pytest.param(
        lambda f: f.unique("i"), TypeError, "expected a sequence", id="string-unique-subset"
    ),
    pytest.param(
        lambda f: f.drop_nulls({"i"}), TypeError, "expected a sequence", id="set-drop-nulls-subset"
    ),
]


@pytest.mark.parametrize(("build", "error", "message"), CONSTRUCTION_ERRORS)
def test_invalid_arguments_fail_at_construction(
    build: Pipeline, error: type[Exception], message: str
) -> None:
    assert_fails(lambda: build(DF), error, message, DF, SIDE)
    assert_fails(lambda: build(DF.lazy()), error, message, DF, SIDE)


@pytest.mark.parametrize("operand", [None, DF["i"], {"k": [1]}])
def test_binary_operands_must_be_frames(operand: object) -> None:
    message = "^other must be a LazyFrame or a DataFrame$"
    with pytest.raises(TypeError, match=message):
        DF.lazy().join(cast(DataFrame, operand), on="k")
    with pytest.raises(TypeError, match=message):
        DF.lazy().vstack(cast(DataFrame, operand))


@pytest.mark.parametrize("optimize", [None, 1, "yes"])
def test_optimize_must_be_a_bool(optimize: object) -> None:
    with pytest.raises(TypeError, match="^optimize must be a bool$"):
        DF.lazy().collect(optimize=cast(bool, optimize))
    with pytest.raises(TypeError, match="^optimize must be a bool$"):
        DF.lazy().explain(optimize=cast(bool, optimize))


def test_branches_are_independent_and_share_their_input() -> None:
    base = DF.lazy()
    filtered, projected = base.filter(col("i") > 0), base.select("i")
    assert contents(projected.collect()) == contents(DF.select("i"))
    assert contents(filtered.collect()) == contents(DF.filter(col("i") > 0))
    extended = filtered.select("k")
    assert contents(extended.collect()) == contents(DF.filter(col("i") > 0).select("k"))
    assert contents(filtered.collect()) == contents(DF.filter(col("i") > 0))
    assert base.collect() is DF
    assert isinstance(filtered._plan, plan.Filter)
    assert isinstance(extended._plan, plan.Select)
    assert filtered._plan.child is base._plan
    assert extended._plan.child is filtered._plan
    assert isinstance(base._plan, plan.Source)
    assert base._plan.frame is DF
    with pytest.raises(FrozenInstanceError):
        base._plan.frame = SIDE  # type: ignore[misc]


def test_failed_queries_can_be_extended_and_collected_again() -> None:
    failing = DF.lazy().with_columns((col("i") + INT64_MAX).alias("big"))
    with pytest.raises(ComputeError, match="^Int64 overflow$"):
        failing.collect()
    with pytest.raises(ComputeError, match="^Int64 overflow$"):
        failing.select("k").collect(optimize=False)
    assert contents(DF.lazy().select("k").collect()) == contents(DF.select("k"))


def test_caller_owned_arguments_are_snapshotted() -> None:
    by: list[str | Expr] = ["k", "i"]
    descending, nulls_last = [True, False], [False, True]
    mapping = {"i": "j"}
    subset, nulls = ["k"], ["k", "i"]
    on, left_on, right_on = ["k"], ["i"], ["n"]
    queries = [
        DF.lazy().sort(by, descending=descending, nulls_last=nulls_last),
        DF.lazy().rename(mapping),
        DF.lazy().unique(subset),
        DF.lazy().drop_nulls(nulls),
        DF.lazy().join(SIDE, on=on),
        DF.lazy().join(SIDE, left_on=left_on, right_on=right_on),
    ]
    expected = [
        DF.sort(by, descending=descending, nulls_last=nulls_last),
        DF.rename(mapping),
        DF.unique(subset),
        DF.drop_nulls(nulls),
        DF.join(SIDE, on=on),
        DF.join(SIDE, left_on=left_on, right_on=right_on),
    ]
    descriptions = [query.explain() for query in queries]
    for names in (subset, nulls, on, left_on, right_on):
        names[:] = ["missing"]
    by.clear()
    descending.append(True)
    nulls_last.clear()
    mapping["f"] = "i"
    for query, result, description in zip(queries, expected, descriptions, strict=True):
        assert contents(query.collect()) == contents(result)
        assert query.explain() == description


def test_building_and_explaining_execute_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    methods = "select with_columns filter sort join drop rename unique drop_nulls vstack".split()
    for method in (*methods, "head", "tail", "group_by"):
        original = getattr(DataFrame, method)

        def record(*args: Any, name: str = method, run: Any = original, **kwargs: Any) -> Any:
            calls.append(name)
            return run(*args, **kwargs)

        monkeypatch.setattr(DataFrame, method, record)
    left = DF.lazy().filter(col("i") > 0).head(3)
    right = SIDE.lazy().rename({"n": "m"}).drop("i").tail(4)
    query = (
        left.join(right, on="k")
        .with_columns(col("i").sum().over("k").alias("t"))
        .sort("m")
        .unique()
        .drop_nulls(["k"])
        .group_by("k")
        .agg(col("t").max())
        .select("t")
    )
    stacked = query.vstack(query)
    stacked.explain()
    assert calls == []
    stacked.collect(optimize=False)
    once = ["filter", "head", "rename", "drop", "tail", "join", "with_columns", "sort", "unique"]
    once += ["drop_nulls", "group_by", "select"]
    assert calls == [*once, *once, "vstack"]


def test_expressions_are_not_evaluated_before_collect(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise AssertionError("expression evaluated early")

    overflow = (col("i") + INT64_MAX).alias("big")
    with monkeypatch.context() as patch:
        patch.setattr("miniframe.frame.evaluate_expr", fail)
        patch.setattr("miniframe.frame.evaluate_grouped", fail)
        query = DF.lazy().filter(overflow > 0).with_columns(overflow).select("big")
        grouped = query.group_by("big").agg(col("big").sum())
        description = query.explain() + grouped.explain()
        with pytest.raises(AssertionError, match="^expression evaluated early$"):
            query.collect()
    assert description == query.explain() + grouped.explain()
    with pytest.raises(ComputeError, match="^Int64 overflow"):
        query.collect()


def test_explain_unary_plan() -> None:
    query = (
        DF.lazy()
        .filter((col("i") > 0) & ~col("b"))
        .with_columns((-col("i")).alias("neg"), col("f").fill_null(0.5).cast(Int64))
        .sort(["k", col("neg")], descending=[True, False])
        .rename({"neg": "a'b"})
        .drop("c", "b")
        .drop_nulls(["k"])
        .unique()
        .tail(4)
        .head(2)
        .group_by("k", col("i").is_null())
        .agg(col("f").sum().alias("total"))
        .select("k", lit("x\n").alias("text"))
    )
    expected = """\
SELECT ['k', lit('x\\n').alias('text')]
  GROUP_BY ['k', col('i').is_null()] AGG [col('f').sum().alias('total')]
    HEAD [2]
      TAIL [4]
        UNIQUE [*]
          DROP_NULLS ['k']
            DROP ['c', 'b']
              RENAME ['neg' -> "a'b"]
                SORT ['k', col('neg')] descending=[True, False], nulls_last=False
                  WITH_COLUMNS [(-col('i')).alias('neg'), col('f').fill_null(0.5).cast(Int64)]
                    FILTER [((col('i') > lit(0)) & (~col('b')))]
                      SOURCE ['k': String, 'i': Int64, 'f': Float64, 'b': Boolean, \
'c': Categorical] rows=6"""
    assert query.explain(optimize=False) == expected


def test_explain_binary_plan() -> None:
    left = DataFrame({"k": [1]}).lazy().head(1)
    right = DataFrame(schema={"r": Int64})
    query = left.join(right, left_on="k", right_on=["r"], how="left", suffix="_x").vstack(left)
    assert (
        query.explain()
        == """\
VSTACK
  LEFT: JOIN [how='left', left_on=['k'], right_on=['r'], suffix='_x']
    LEFT: HEAD [1]
      SOURCE ['k': Int64] rows=1
    RIGHT: SOURCE ['r': Int64] rows=0
  RIGHT: HEAD [1]
    SOURCE ['k': Int64] rows=1"""
    )


@pytest.mark.parametrize(
    ("expr", "text"),
    [
        (col("a") + 1, "(col('a') + lit(1))"),
        (2 - col("a"), "(lit(2) - col('a'))"),
        (col("a") * col("b") / 2.0, "((col('a') * col('b')) / lit(2.0))"),
        (col("a") == None, "(col('a') == lit(None))"),  # noqa: E711
        (col("a") != 1, "(col('a') != lit(1))"),
        (col("a") < 1, "(col('a') < lit(1))"),
        (col("a") <= 1, "(col('a') <= lit(1))"),
        (col("a") >= 1, "(col('a') >= lit(1))"),
        (col("a") | True, "(col('a') | lit(True))"),
        (col("a").is_not_null(), "col('a').is_not_null()"),
        (col("a").n_unique(), "col('a').n_unique()"),
        (col("a").cum_min(), "col('a').cum_min()"),
        (col("a").rolling_mean(3, 1), "col('a').rolling_mean(3, 1)"),
        (col("a").rank("dense", True), "col('a').rank('dense', True)"),
        (col("a").shift(-2), "col('a').shift(-2)"),
        (
            col("a").sum().over("k", col("b") + 1),
            "col('a').sum().over(col('k'), (col('b') + lit(1)))",
        ),
        (col("").alias("猫"), "col('').alias('猫')"),
    ],
)
def test_explain_expressions(expr: Expr, text: str) -> None:
    assert DataFrame().lazy().select(expr).explain() == f"SELECT [{text}]\n  SOURCE [] rows=0"


@pytest.mark.parametrize(
    ("expr", "text"),
    [
        pytest.param(lit(nan), "lit(float('nan'))", id="nan"),
        pytest.param(lit(inf), "lit(float('inf'))", id="inf"),
        pytest.param(lit(-inf), "lit(float('-inf'))", id="negative-inf"),
        pytest.param(lit(0.0), "lit(0.0)", id="zero"),
        pytest.param(lit(-0.0), "lit(-0.0)", id="negative-zero"),
        pytest.param(lit(1e300), "lit(1e+300)", id="large-finite"),
        pytest.param(lit(-2.5), "lit(-2.5)", id="finite"),
        pytest.param(lit("nan"), "lit('nan')", id="text-nan"),
        pytest.param(lit("-inf"), "lit('-inf')", id="text-inf"),
        pytest.param(lit(None).cast(Float64), "lit(None).cast(Float64)", id="typed-null"),
        pytest.param(lit(nan).cast(Int64), "lit(float('nan')).cast(Int64)", id="cast"),
        pytest.param(col("f").fill_null(nan), "col('f').fill_null(float('nan'))", id="fill"),
        pytest.param(
            col("f").fill_null(-inf).alias("g"),
            "col('f').fill_null(float('-inf')).alias('g')",
            id="fill-alias",
        ),
        pytest.param(col("f").fill_null("inf"), "col('f').fill_null('inf')", id="fill-text"),
        pytest.param(
            (col("f") + inf) * -col("f").fill_null(nan),
            "((col('f') + lit(float('inf'))) * (-col('f').fill_null(float('nan'))))",
            id="nested",
        ),
        pytest.param(
            lit(-inf).max().over("k").alias("m"),
            "lit(float('-inf')).max().over(col('k')).alias('m')",
            id="over",
        ),
    ],
)
def test_explain_writes_nonfinite_floats_unambiguously(expr: Expr, text: str) -> None:
    query = DataFrame().lazy().select(expr)
    for optimize in (False, True):
        assert query.explain(optimize=optimize) == f"SELECT [{text}]\n  SOURCE [] rows=0"


def test_explain_of_a_failing_query_with_nonfinite_values_runs_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise AssertionError("expression evaluated by explain")

    source = DataFrame({"s": ["oops"]})
    query = source.lazy().with_columns(
        col("s").cast(Int64).alias("i"), (lit(1.0) / 0).alias("t"), lit(nan).alias("n")
    )
    with monkeypatch.context() as patch:
        patch.setattr("miniframe.frame.evaluate_expr", fail)
        plain = query.explain(optimize=False)
        optimized = query.explain(optimize=True)
    assert plain == (
        "WITH_COLUMNS [col('s').cast(Int64).alias('i'), (lit(1.0) / lit(0)).alias('t'), "
        "lit(float('nan')).alias('n')]\n  SOURCE ['s': String] rows=1"
    )
    assert optimized == (
        "WITH_COLUMNS [col('s').cast(Int64).alias('i'), lit(float('inf')).alias('t'), "
        "lit(float('nan')).alias('n')]\n  SOURCE ['s': String] rows=1"
    )
    assert_fails(
        query.collect, ComputeError, "String to Int64 at position 0: expected a decimal integer"
    )


@dataclass(frozen=True)
class Step:
    method: str
    args: tuple[Any, ...] = ()
    options: dict[str, Any] = field(default_factory=dict)
    aggregates: tuple[Expr, ...] = ()

    def apply(self, frame: Frame) -> Frame:
        result = getattr(frame, self.method)(*self.args, **self.options)
        return result.agg(*self.aggregates) if self.method == "group_by" else result


@st.composite
def pipelines(draw: st.DrawFn) -> tuple[DataFrame, list[Step]]:
    height, schema, data = draw(frame_inputs())
    df = make_frame(height, schema, data)
    steps: list[Step] = []
    joined = False

    def subset() -> list[str]:
        return draw(st.lists(st.sampled_from(list(schema)), unique=True, max_size=3))

    for number in range(draw(st.integers(1, 6))):
        new = f"new{number}"
        kinds = ["add-literal", "slice", "vstack"]
        if schema:
            kinds += ["select", "filter", "compute", "sort", "unique", "drop_nulls", "drop"]
            kinds += ["rename", "group_by"] + ([] if joined else ["join"])
        kind = draw(st.sampled_from(kinds))
        name = draw(st.sampled_from(list(schema))) if schema else ""
        dtype = schema.get(name, Int64)
        if kind == "add-literal":
            literal = draw(st.sampled_from([lit(number), (lit(number) + 1) * -lit(2)]))
            steps.append(Step("with_columns", (literal.alias(new),)))
            schema = schema | {new: Int64}
        elif kind == "slice":
            method = draw(st.sampled_from(["head", "tail"]))
            steps.append(Step(method, (draw(st.integers(0, 12)),)))
        elif kind == "vstack":
            count = draw(st.integers(0, 3))
            extra = {n: draw(values(t, count)) for n, t in schema.items()}
            steps.append(Step("vstack", (make_frame(count, schema, extra),)))
        elif kind == "select":
            names = subset()
            steps.append(Step("select", (*names, col(name).is_null().alias(new))))
            schema = {n: schema[n] for n in names} | {new: Boolean}
        elif kind == "filter":
            predicates = [
                col(name).is_not_null(),
                col(name) == col(name),
                col(name).is_null() | (lit(1) + 1 > 1),
            ]
            if dtype is Boolean:
                predicates.append(col(name))
            if dtype is Int64:
                predicates.append(col(name) > 0)
            steps.append(Step("filter", (draw(st.sampled_from(predicates)),)))
        elif kind == "compute":
            computed: list[tuple[Expr, DType]] = [
                (col(name).shift(1), dtype),
                (col(name).cum_max(), dtype),
                (col(name).count().over(name), Int64),
                (col(name).rank(), Float64),
                (col(name).first(), dtype),
            ]
            expr, result = draw(st.sampled_from(computed))
            steps.append(Step("with_columns", (expr.alias(new),)))
            schema = schema | {new: result}
        elif kind == "sort":
            keys = [name, *(n for n in subset() if n != name)]
            flags = draw(st.lists(st.booleans(), min_size=len(keys), max_size=len(keys)))
            options = {"descending": flags, "nulls_last": draw(st.booleans())}
            steps.append(Step("sort", (keys,), options))
        elif kind in ("unique", "drop_nulls"):
            steps.append(Step(kind, (draw(st.none() | st.just(subset())),)))
        elif kind == "drop":
            steps.append(Step("drop", (name,)))
            schema = {n: t for n, t in schema.items() if n != name}
        elif kind == "rename":
            steps.append(Step("rename", ({name: new},)))
            schema = {new if n == name else n: t for n, t in schema.items()}
        elif kind == "group_by":
            other = draw(st.sampled_from(list(schema)))
            aggregates = (col(other).max().alias(new), col(other).count().alias(new + "n"))
            steps.append(Step("group_by", (name,), aggregates=aggregates))
            schema = {name: dtype, new: schema[other], new + "n": Int64}
        else:
            joined = True
            side = DataFrame(
                {name: draw(values(dtype, 3)), new: range(3)}, schema={name: dtype, new: Int64}
            )
            how = draw(st.sampled_from(["inner", "left", "right", "full"]))
            steps.append(Step("join", (side,), {"on": name, "how": how}))
            schema = schema | {new: Int64}
    return df, steps


@given(pipelines())
def test_generated_pipelines_match_eager(case: tuple[DataFrame, list[Step]]) -> None:
    df, steps = case

    def build(frame: Frame) -> Frame:
        for step in steps:
            frame = step.apply(frame)
        return frame

    assert_equivalent(build, df)


def safe_predicates(schema: dict[str, DType]) -> st.SearchStrategy[Expr]:
    predicates = [lit(True), lit(None).cast(Boolean), ~lit(False) | (lit(1) > 2)]
    for name, dtype in schema.items():
        column = col(name)
        predicates += [column.is_null(), ~column.is_null(), column == column]
        if dtype is Boolean:
            predicates += [column, ~column, column | lit(None).cast(Boolean)]
        elif dtype.is_numeric:
            predicates += [column > lit(1) - 2, column <= 0.5, column != lit(0)]
        else:
            predicates += [column >= "a", column != lit("q").alias("x")]
    return st.sampled_from(predicates)


@given(pipelines(), st.data())
def test_generated_rewrites_match_eager(
    case: tuple[DataFrame, list[Step]], data: st.DataObject
) -> None:
    df, steps = case
    predicates = data.draw(st.lists(safe_predicates(df.schema), min_size=2, max_size=4))
    left, right, divisor = data.draw(st.tuples(*[st.integers(-9, 9)] * 3))
    constant = (lit(left) * right - 1) / lit(divisor)
    steps = [
        *(Step("filter", (predicate,)) for predicate in predicates),
        *steps,
        Step("with_columns", (constant.alias("constant"), (lit(left) < right).alias("flag"))),
    ]

    def build(frame: Frame) -> Frame:
        for step in steps:
            frame = step.apply(frame)
        return frame

    assert_equivalent(build, df)
    query = build(df.lazy())
    original, optimized = query.explain(optimize=False), query.explain(optimize=True)
    merged = original.count("FILTER [") - optimized.count("FILTER [")
    assert merged >= len(predicates) - 1
    assert optimized.splitlines()[0].endswith(f"lit({left < right}).alias('flag')]")
