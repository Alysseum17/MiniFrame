from collections.abc import Callable, Iterable, Iterator, Sequence
from math import inf, isnan, nan
from struct import pack
from typing import cast

import polars as pl
import pytest
from helpers import assert_fails, column_of
from hypothesis import given
from hypothesis import strategies as st
from strategies import frame_snapshot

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
from miniframe.dtype import INT64_MAX
from miniframe.ops import window as window_ops
from miniframe.ops.groupby import Partition
from miniframe.ops.window import RankMethod

A = col("a")


def assert_window(
    df: DataFrame, expr: Expr, dtype: DType, expected: list[CellValue], *keys: str | Expr
) -> None:
    result = df.select(expr.over(*(keys or ("k",))).alias("result"))
    assert result.schema == {"result": dtype}
    assert result["result"].to_list() == expected


@pytest.mark.parametrize(
    ("expr", "dtype", "expected"),
    [
        pytest.param(A.cum_sum(), Int64, [3, 10, None, 30, 4, -2, None, None], id="cumulative-sum"),
        pytest.param(A.cum_min(), Int64, [3, 10, None, 10, 1, -2, None, None], id="cumulative-min"),
        pytest.param(A.cum_max(), Int64, [3, 10, None, 20, 3, -2, None, None], id="cumulative-max"),
        pytest.param(
            A.rolling_sum(2),
            Int64,
            [None, None, None, 30, None, None, None, None],
            id="rolling-sum",
        ),
        pytest.param(
            A.rolling_sum(9, 0),
            Int64,
            [3, 10, 3, 30, 4, -2, 0, 0],
            id="oversized-window-zero-minimum",
        ),
        pytest.param(
            A.rolling_mean(2, 1),
            Float64,
            [3.0, 10.0, 3.0, 15.0, 1.0, -2.0, None, None],
            id="rolling-mean",
        ),
        pytest.param(
            A.rolling_min(2, 1), Int64, [3, 10, 3, 10, 1, -2, None, None], id="rolling-min"
        ),
        pytest.param(
            A.rolling_max(2, 1), Int64, [3, 10, 3, 20, 1, -2, None, None], id="rolling-max"
        ),
        pytest.param(A.rank(), Float64, [2.0, 1.0, None, 2.0, 1.0, 1.0, None, None], id="rank"),
        pytest.param(
            A.shift(1), Int64, [None, None, 3, 10, None, None, None, None], id="shift-later"
        ),
        pytest.param(
            A.shift(-1), Int64, [None, 20, 1, None, None, None, None, None], id="shift-earlier"
        ),
        pytest.param(A.shift(0), Int64, [3, 10, None, 20, 1, -2, None, None], id="identity-shift"),
    ],
)
def test_window_restores_interleaved_rows_and_types(
    expr: Expr, dtype: DType, expected: list[CellValue]
) -> None:
    frame = DataFrame(
        {
            "k": ["x", "y", "x", "y", "x", "single", None, None],
            "a": [3, 10, None, 20, 1, -2, None, None],
        }
    )
    before = frame_snapshot(frame)
    assert_window(frame, expr, dtype, expected)
    assert_window(frame.head(0), expr, dtype, [])
    assert frame_snapshot(frame) == before


@pytest.mark.parametrize(
    ("method", "descending", "dtype", "expected"),
    [
        pytest.param(
            "average", False, Float64, [2.5, 1.5, 1.0, 2.5, 1.5, None], id="average-ascending"
        ),
        pytest.param(
            "average", True, Float64, [1.5, 1.5, 3.0, 1.5, 1.5, None], id="average-descending"
        ),
        pytest.param("min", False, Int64, [2, 1, 1, 2, 1, None], id="min-ascending"),
        pytest.param("min", True, Int64, [1, 1, 3, 1, 1, None], id="min-descending"),
        pytest.param("max", False, Int64, [3, 2, 1, 3, 2, None], id="max-ascending"),
        pytest.param("max", True, Int64, [2, 2, 3, 2, 2, None], id="max-descending"),
        pytest.param("dense", False, Int64, [2, 1, 1, 2, 1, None], id="dense-ascending"),
        pytest.param("dense", True, Int64, [1, 1, 2, 1, 1, None], id="dense-descending"),
        pytest.param("ordinal", False, Int64, [2, 1, 1, 3, 2, None], id="ordinal-ascending"),
        pytest.param("ordinal", True, Int64, [1, 1, 3, 2, 2, None], id="ordinal-descending"),
    ],
)
def test_rank_methods_within_groups(
    method: RankMethod, descending: bool, dtype: DType, expected: list[CellValue]
) -> None:
    frame = DataFrame({"k": ["x", "y", "x", "x", "y", "x"], "a": [2, 7, 1, 2, 7, None]})
    assert_window(frame, A.rank(method, descending), dtype, expected)


def test_partitioned_expressions_compose_and_keep_aliases() -> None:
    frame = DataFrame({"k": ["x", "y", "x", "y", "x"], "a": [1, 10, 2, 20, 3]})
    before = frame_snapshot(frame)
    running = A.cum_sum().alias("running").over("k")
    shifted = A.shift(1).over("k").alias("previous")
    rolling = A.rolling_sum(2).over("k").alias("rolling")
    added = (A.cum_sum().over("k") + 1).alias("plus")
    result = frame.select(running, shifted, rolling, added)
    assert result.columns == ["running", "previous", "rolling", "plus"]
    assert result.rows() == [
        (1, None, None, 2),
        (10, None, None, 11),
        (3, 1, 3, 4),
        (30, 10, 30, 31),
        (6, 2, 5, 7),
    ]
    assert (
        frame.with_columns(running, shifted)
        .select("running", "previous")
        .equals(result.select("running", "previous"))
    )
    assert frame_snapshot(frame) == before


@pytest.mark.parametrize(
    ("expr", "dtype", "expected"),
    [
        pytest.param(
            (A - A.mean()).cum_sum(), Float64, [-1.0, -5.0, -1.0, 0.0, 0.0], id="centered-prefix"
        ),
        pytest.param(
            A.shift(1).rolling_sum(2), Int64, [None, None, None, None, 3], id="nested-windows"
        ),
        pytest.param(lit(1).cum_sum(), Int64, [1, 1, 2, 2, 3], id="scalar-broadcast"),
    ],
)
def test_complete_window_expression_runs_in_group(
    expr: Expr, dtype: DType, expected: list[CellValue]
) -> None:
    frame = DataFrame({"k": ["x", "y", "x", "y", "x"], "a": [1, 10, 2, 20, 3]})
    assert_window(frame, expr, dtype, expected)


def test_expression_keys_are_evaluated_on_the_input() -> None:
    frame = DataFrame({"k": [1, 2, 1, 2, 1], "a": [1, 10, 2, 20, 3]})
    assert_window(frame, A.cum_sum(), Int64, [1, 10, 2, 30, 5], col("k").shift(1))
    assert_window(frame, A.cum_sum(), Int64, [1, 11, 13, 33, 36], lit("one group"))
    assert_window(frame, A.cum_sum(), Int64, [1, 10, 3, 30, 6], col("k") + 1, "k")
    adjacent = DataFrame({"k": ["x", "x", "y", "y"], "a": [1, 2, 3, 4]})
    assert_window(adjacent, A.cum_sum(), Int64, [1, 3, 3, 7])


@pytest.mark.parametrize(
    ("values", "dtype", "expr", "expected"),
    [
        pytest.param(
            [True, False, None, True, False],
            Boolean,
            A.cum_max(),
            [True, False, None, True, True],
            id="boolean-extrema",
        ),
        pytest.param(
            ["z", "pear", None, "apple", "a"],
            String,
            A.rolling_min(2, 1),
            ["z", "pear", "z", "apple", "a"],
            id="unicode-extrema",
        ),
        pytest.param(
            ["rose", "pear", None, "lime", "lime"],
            Categorical,
            A.shift(1),
            [None, None, "rose", "pear", None],
            id="categorical-shift",
        ),
    ],
)
def test_partitioned_windows_preserve_nonnumeric_dtypes(
    values: list[CellValue], dtype: DType, expr: Expr, expected: list[CellValue]
) -> None:
    frame = DataFrame({"k": ["a", "b", "a", "b", "a"], "a": values}, schema={"a": dtype})
    assert_window(frame, expr, dtype, expected)
    assert_window(frame.head(0), expr, dtype, [])


def test_categorical_scatter_reencodes_different_group_dictionaries() -> None:
    frame = DataFrame({"k": ["x", "y", "x", "y"], "a": ["a", "b", "b", "a"]})
    assert_window(frame, A.cast(Categorical).shift(0), Categorical, ["a", "b", "b", "a"])


@pytest.mark.parametrize("expr", [A.cum_sum(), A.rolling_sum(2)], ids=["prefix", "rolling-window"])
def test_partition_local_int64_overflow_leaves_frame_unchanged(expr: Expr) -> None:
    frame = DataFrame({"k": ["x", "y", "x", "y", "x"], "a": [INT64_MAX, -INT64_MAX, 1, 2, -1]})
    before = frame_snapshot(frame)
    with pytest.raises(ComputeError, match="^Int64 overflow$"):
        frame.select(expr.over("k"))
    assert frame_snapshot(frame) == before
    assert_window(frame, A.rolling_sum(3), Int64, [None, None, None, None, INT64_MAX])


def test_partitioned_float_totals_keep_exact_cancellation() -> None:
    frame = DataFrame({"k": [1, 2, 1, 2, 1], "a": [1e300, 3.0, 1.5, None, -1e300]})
    assert_window(frame, A.cum_sum(), Float64, [1e300, 3.0, 1e300, None, 1.5])
    assert_window(frame, A.rolling_sum(3), Float64, [None, None, None, None, 1.5])


@pytest.mark.parametrize("height", [0, 2], ids=["empty", "populated"])
@pytest.mark.parametrize(
    ("expr", "error", "message"),
    [
        pytest.param(
            col("missing").shift(1).over("k"),
            ColumnNotFoundError,
            "column not found: 'missing'",
            id="missing-source",
        ),
        pytest.param(
            A.shift(1).over("missing"),
            ColumnNotFoundError,
            "column not found: 'missing'",
            id="missing-key",
        ),
        pytest.param(
            col("flag").cum_sum().over("k"),
            SchemaError,
            "sum requires a numeric operand, got Boolean",
            id="invalid-cumulative-dtype",
        ),
        pytest.param(
            col("text").rolling_mean(2).over("k"),
            SchemaError,
            "mean requires a numeric operand, got String",
            id="invalid-rolling-dtype",
        ),
        pytest.param(
            lit(None).shift(1).over("k"),
            SchemaError,
            "an untyped null needs a dtype to broadcast",
            id="untyped-null",
        ),
        pytest.param(
            A.shift(1).over(A.sum()),
            ShapeError,
            "over keys cannot contain an aggregation or over",
            id="aggregate-key",
        ),
        pytest.param(
            A.shift(1).over(A.rank().over("k")),
            ShapeError,
            "over keys cannot contain an aggregation or over",
            id="over-key",
        ),
    ],
)
def test_partitioned_window_validates_schema_even_without_groups(
    height: int, expr: Expr, error: type[Exception], message: str
) -> None:
    frame = DataFrame(
        {"k": [1] * height, "a": [2] * height, "flag": [True] * height, "text": ["a"] * height},
        schema={"k": Int64, "a": Int64, "flag": Boolean, "text": String},
    )
    with pytest.raises(error, match=f"^{message}$"):
        frame.select(expr)


INNER_OVER = A.shift(1).over("k")


@pytest.mark.parametrize("height", [0, 2], ids=["empty", "populated"])
@pytest.mark.parametrize(
    "expr",
    [
        pytest.param(INNER_OVER.shift(1), id="direct"),
        pytest.param(INNER_OVER.alias("inner").cum_sum().alias("outer"), id="aliases"),
        pytest.param((-INNER_OVER).rolling_mean(2), id="unary"),
        pytest.param((col("missing") + INNER_OVER).rank(), id="binary"),
    ],
)
def test_nested_over_in_window_operands_is_rejected(height: int, expr: Expr) -> None:
    frame = DataFrame({"k": [1] * height, "a": [2] * height}, schema={"k": Int64, "a": Int64})
    with pytest.raises(ShapeError, match="^over cannot be nested inside a partitioned window$"):
        frame.select(expr.over("k"))


def test_partitioned_window_projection_rejects_duplicate_output_names() -> None:
    frame = DataFrame({"k": ["x"], "a": [1]})
    with pytest.raises(SchemaError, match="^duplicate output name: 'a'$"):
        frame.select(A.shift(1).over("k"), A.rank().over("k"))


@pytest.mark.parametrize(
    ("build", "error", "message"),
    [
        pytest.param(
            lambda: A.shift(1).over(),
            ValueError,
            "over requires at least one grouping key",
            id="missing-keys",
        ),
        pytest.param(
            lambda: A.shift(1).over(cast(str, 1)),
            TypeError,
            "grouping keys must be strings or expressions",
            id="key-type",
        ),
        pytest.param(
            lambda: A.rolling_sum(0).over("k"),
            ValueError,
            "window_size must be positive",
            id="window-size",
        ),
        pytest.param(
            lambda: A.rolling_sum(2, 3).over("k"),
            ValueError,
            "min_periods must be between zero and window_size",
            id="min-periods",
        ),
        pytest.param(
            lambda: A.rank(cast(RankMethod, "random")).over("k"),
            ValueError,
            "unsupported ranking method: 'random'",
            id="rank-method",
        ),
        pytest.param(
            lambda: A.shift(True).over("k"),
            TypeError,
            "shift offset must be a built-in integer",
            id="shift-type",
        ),
    ],
)
def test_partitioned_window_argument_validation(
    build: Callable[[], Expr], error: type[Exception], message: str
) -> None:
    with pytest.raises(error, match=f"^{message}$"):
        build()


def test_partitioned_window_builds_one_partition_and_gathers_only_references(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frame = DataFrame({"k": [1, 2, 1, 2], "a": [2, 3, 4, 5], "unused": [0] * 4})
    source = column_of(frame["a"])
    partitions: list[int] = []
    gathered: list[tuple[int, ...]] = []
    build = Partition.from_keys
    take = Column.take

    def from_keys(cls: type[Partition], keys: Sequence[Column], height: int) -> Partition:
        partitions.append(height)
        assert [key.to_list() for key in keys] == [[2, 3, 2, 3]]
        return build(keys, height)

    def take_rows(column: Column, indices: Iterable[int]) -> Column:
        assert column is source
        rows = tuple(indices)
        gathered.append(rows)
        return take(column, rows)

    monkeypatch.setattr(Partition, "from_keys", classmethod(from_keys))
    monkeypatch.setattr(Column, "take", take_rows)
    assert_window(frame, A.cum_sum(), Int64, [2, 3, 6, 8], col("k") + 1)
    assert partitions == [4]
    assert gathered == [(0, 2), (1, 3)]


def test_literal_window_broadcast_differs_from_polars() -> None:
    keys = ["x", "y", "x"]
    assert_window(DataFrame({"k": keys}), lit(1).cum_sum(), Int64, [1, 1, 2])
    assert pl.DataFrame({"k": keys}).select(pl.lit(1).cum_sum().over("k")).rows() == [
        (1,),
        (1,),
        (1,),
    ]


type GroupKey = tuple[float | None, str | None]


@st.composite
def interleaved_keys(draw: st.DrawFn) -> list[GroupKey]:
    base: list[GroupKey] = [
        (None, "a"),
        (nan, None),
        (-0.0, "a"),
        (None, "a"),
        (nan, None),
        (0.0, "a"),
        (0.0, "b"),
        (nan, None),
    ]
    extra = draw(st.lists(st.sampled_from([*base, (1.0, "b"), (None, None)]), max_size=12))
    return base + extra


def same_key(left: GroupKey, right: GroupKey) -> bool:
    x, label = left
    y, other_label = right
    return label == other_label and (
        x == y or (x is not None and y is not None and isnan(x) and isnan(y))
    )


def floating_bits(value: CellValue) -> CellValue | bytes:
    if isinstance(value, float):
        return "NaN" if isnan(value) else pack(">d", value)
    return value


type WindowCase = tuple[str, Expr, pl.Expr, DType, pl.DataType]


def windows(
    size: int, minimum: int, method: RankMethod, descending: bool, shift: int, value_dtype: DType
) -> Iterator[WindowCase]:
    p = pl.col("a")
    polars_values = pl.Float64() if value_dtype is Float64 else pl.Int64()
    yield "cum_sum", A.cum_sum(), p.cum_sum(), value_dtype, polars_values
    yield "cum_min", A.cum_min(), p.cum_min(), value_dtype, polars_values
    yield "cum_max", A.cum_max(), p.cum_max(), value_dtype, polars_values
    yield (
        "rolling_sum",
        A.rolling_sum(size, minimum),
        p.rolling_sum(size, min_samples=minimum),
        value_dtype,
        polars_values,
    )
    yield (
        "rolling_mean",
        A.rolling_mean(size, minimum),
        p.rolling_mean(size, min_samples=minimum),
        Float64,
        pl.Float64(),
    )
    yield (
        "rolling_min",
        A.rolling_min(size, minimum),
        p.rolling_min(size, min_samples=minimum),
        value_dtype,
        polars_values,
    )
    yield (
        "rolling_max",
        A.rolling_max(size, minimum),
        p.rolling_max(size, min_samples=minimum),
        value_dtype,
        polars_values,
    )
    ours = Float64 if method == "average" else Int64
    theirs = pl.Float64() if method == "average" else pl.UInt32()
    yield "rank", A.rank(method, descending), p.rank(method, descending=descending), ours, theirs
    yield "shift", A.shift(shift), p.shift(shift), value_dtype, polars_values


def frame_data(keys: list[GroupKey], values: list[CellValue]) -> dict[str, list[CellValue]]:
    return {"k": [key for key, _ in keys], "label": [label for _, label in keys], "a": values}


RANK_METHODS: tuple[RankMethod, ...] = ("average", "min", "max", "dense", "ordinal")


@given(
    keys=interleaved_keys(),
    data=st.data(),
    size=st.integers(1, 7),
    method=st.sampled_from(RANK_METHODS),
    descending=st.booleans(),
    shift=st.integers(-6, 6),
)
def test_partition_equivalence(
    keys: list[GroupKey],
    data: st.DataObject,
    size: int,
    method: RankMethod,
    descending: bool,
    shift: int,
) -> None:
    height = len(keys)
    samples = st.sampled_from([None, nan, inf, -inf, -0.0, 0.0, 1.5, -3.0])
    values: list[CellValue] = data.draw(st.lists(samples, min_size=height, max_size=height))
    minimum = data.draw(st.integers(0, size))
    frame = DataFrame(
        frame_data(keys, values), schema={"k": Float64, "label": String, "a": Float64}
    )
    cases = list(windows(size, minimum, method, descending, shift, Float64))
    actual = frame.select(*(expr.over("k", "label").alias(name) for name, expr, _, _, _ in cases))
    seen: set[int] = set()
    reference: dict[int, tuple[CellValue, ...]] = {}
    for i, key in enumerate(keys):
        if i in seen:
            continue
        rows = [row for row, other in enumerate(keys) if same_key(key, other)]
        seen.update(rows)
        group = DataFrame({"a": [values[row] for row in rows]}, schema={"a": Float64})
        expected = group.select(*(expr.alias(name) for name, expr, _, _, _ in cases))
        assert actual.schema == expected.schema
        reference.update(zip(rows, expected.rows(), strict=True))
    assert [tuple(map(floating_bits, row)) for row in actual.rows()] == [
        tuple(map(floating_bits, reference[i])) for i in range(height)
    ]


@given(
    keys=interleaved_keys(),
    data=st.data(),
    size=st.integers(1, 7),
    method=st.sampled_from(RANK_METHODS),
    descending=st.booleans(),
    shift=st.integers(-6, 6),
)
def test_partitioned_windows_match_polars(
    keys: list[GroupKey],
    data: st.DataObject,
    size: int,
    method: RankMethod,
    descending: bool,
    shift: int,
) -> None:
    height = len(keys)
    samples = st.none() | st.integers(-10, 10)
    values: list[CellValue] = data.draw(st.lists(samples, min_size=height, max_size=height))
    minimum = data.draw(st.integers(0, size))
    source = frame_data(keys, values)
    frame = DataFrame(source, schema={"k": Float64, "label": String, "a": Int64})
    oracle = pl.DataFrame(source, schema={"k": pl.Float64, "label": pl.String, "a": pl.Int64})
    cases = list(windows(size, minimum, method, descending, shift, Int64))
    actual = frame.select(*(expr.over("k", "label").alias(name) for name, expr, _, _, _ in cases))
    expected = oracle.select(
        *(expr.over("k", "label").alias(name) for name, _, expr, _, _ in cases)
    )
    assert actual.schema == {name: dtype for name, _, _, dtype, _ in cases}
    assert expected.schema == {name: dtype for name, _, _, _, dtype in cases}
    assert actual.rows() == expected.rows()


def test_a_window_kernel_of_the_wrong_length_fails_instead_of_misaligning_groups(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shift = window_ops.shift

    def truncated(column: Column, n: int) -> Column:
        result = shift(column, n)
        return result.slice(0, len(result) - 1)

    monkeypatch.setattr(window_ops, "shift", truncated)
    frame = DataFrame({"k": [1, 2, 1], "a": [1, 2, 3]})
    assert_fails(
        lambda: frame.select(col("a").shift(1).over("k")),
        ShapeError,
        "partitioned window must return one value per group row",
        frame,
    )
