import operator
from collections.abc import Callable, Sequence
from dataclasses import FrozenInstanceError
from fractions import Fraction
from math import copysign, inf, isnan, nan, ulp
from statistics import stdev, variance
from sys import float_info

import polars as pl
import pytest
from helpers import assert_fails, integer, number
from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import (
    FLOAT_SAMPLES,
    INT_SAMPLES,
    boundary_size,
    frame_snapshot,
    logical_value,
    result_value,
)
from test_join import canonical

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
from miniframe.expr import output_name, root_aggregation
from miniframe.ops import window

METHODS: tuple[window.RankMethod, ...] = ("average", "min", "max", "dense", "ordinal")


def order(value: CellValue) -> tuple[bool, CellValue]:
    if isinstance(value, float) and isnan(value):
        return True, 0
    return False, value


def same(values: Sequence[CellValue], expected: Sequence[CellValue]) -> None:
    assert list(map(result_value, values)) == list(map(result_value, expected))


def test_result_comparison_and_join_key_equivalence() -> None:
    same([0.0, nan, 2.0], [0, -nan, 2])
    for actual, expected in ((0.0, -0.0), (-0.0, 0.0)):
        with pytest.raises(AssertionError):
            same([actual], [expected])
        assert canonical((actual,)) == canonical((expected,))


def check(df: DataFrame, expr: Expr, dtype: DType, expected: Sequence[CellValue]) -> None:
    result = df.select(expr)
    assert result.shape == (df.height, 1)
    series = result[result.columns[0]]
    assert series.dtype is dtype
    same(series.to_list(), expected)


def reference(values: Sequence[CellValue], op: str, minimum: int) -> CellValue:
    valid = [v for v in values if v is not None]
    if len(valid) < minimum:
        return None
    if op in ("min", "max"):
        return (min if op == "min" else max)(valid, key=order, default=None)
    if not valid:
        return None if op == "mean" else 0
    if any(isinstance(v, float) and isnan(v) for v in valid) or (inf in valid and -inf in valid):
        return nan
    if inf in valid:
        return inf
    if -inf in valid:
        return -inf
    total = sum(map(Fraction, valid), Fraction(0))
    if op == "mean":
        total /= len(valid)
    try:
        return float(total) if op == "mean" or isinstance(valid[0], float) else int(total)
    except OverflowError:
        return -inf if total < 0 else inf


def ranks(values: list[CellValue], method: str, descending: bool) -> list[CellValue]:
    valid = [order(v) for v in values if v is not None]
    result: list[CellValue] = []
    for i, value in enumerate(values):
        if value is None:
            result.append(None)
            continue
        key = order(value)
        earlier = [k for k in valid if (k > key if descending else k < key)]
        low, high = len(earlier) + 1, len(earlier) + valid.count(key)
        by_method = {
            "average": (low + high) / 2,
            "min": low,
            "max": high,
            "dense": len(set(earlier)) + 1,
            "ordinal": low + sum(order(v) == key for v in values[:i] if v is not None),
        }
        result.append(by_method[method])
    return result


@pytest.mark.parametrize(
    "values", [[], [None] * 5, [1, None, 3, 4], [None, 4, 4, 2, None, -1, None]]
)
@pytest.mark.parametrize(
    ("size", "minimum"), [(1, None), (2, None), (2, 1), (3, 0), (3, 3), (10, None)]
)
def test_trailing_frames(values: list[int | None], size: int, minimum: int | None) -> None:
    df = DataFrame({"x": values}, schema={"x": Int64})
    for op in ("sum", "mean", "min", "max"):
        expected = [
            reference(
                values[max(0, i - size + 1) : i + 1], op, size if minimum is None else minimum
            )
            for i in range(len(values))
        ]
        check(
            df,
            getattr(col("x"), "rolling_" + op)(size, minimum),
            Float64 if op == "mean" else Int64,
            expected,
        )
    for op in ("sum", "min", "max"):
        check(
            df,
            getattr(col("x"), "cum_" + op)(),
            Int64,
            [
                None if v is None else reference(values[: i + 1], op, 1)
                for i, v in enumerate(values)
            ],
        )


@pytest.mark.parametrize(
    "values",
    [
        [float_info.max, float_info.max, -float_info.max, 1.0, float_info.max, -float_info.max],
        [nan, 1.0, None, 2.0, inf, -inf, 3.0, 0.0, -0.0, -inf, 2.0, 2.0, 4.0],
        [1e300, 1.0, -1e300, 5e-324, -5e-324, 0.0],
    ],
)
def test_float_extremes(values: list[float | None]) -> None:
    df = DataFrame({"x": values})
    for op in ("sum", "mean", "min", "max"):
        check(
            df,
            getattr(col("x"), "rolling_" + op)(3, 0),
            Float64,
            [reference(values[max(0, i - 2) : i + 1], op, 0) for i in range(len(values))],
        )
    for op in ("sum", "min", "max"):
        check(
            df,
            getattr(col("x"), "cum_" + op)(),
            Float64,
            [
                None if v is None else reference(values[: i + 1], op, 1)
                for i, v in enumerate(values)
            ],
        )


def test_signed_zero_extrema() -> None:
    df = DataFrame({"x": [-0.0, 0.0, 0.0]})
    for expr in (col("x").rolling_min(2, 1), col("x").rolling_max(2, 1)):
        assert [copysign(1, number(x)) for x in df.select(expr)["x"].to_list()] == [-1, -1, 1]


@pytest.mark.parametrize(("limit", "step"), [(INT64_MAX, 1), (INT64_MIN, -1)])
def test_int_overflow_only_on_emission(limit: int, step: int) -> None:
    df = DataFrame({"x": [limit, step, -step]})
    for expr in (col("x").rolling_sum(2), col("x").cum_sum()):
        with pytest.raises(ComputeError, match="^Int64 overflow$"):
            df.select(expr)
    check(df, col("x").rolling_sum(3), Int64, [None, None, limit])
    check(df, col("x").rolling_mean(2), Float64, [None, (limit + step) / 2, 0.0])
    check(df, col("x").rolling_sum(1), Int64, [limit, step, -step])


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("descending", [False, True])
@pytest.mark.parametrize(
    ("dtype", "values"),
    [
        (Float64, [nan, 0.0, float("nan"), -0.0, inf, -inf, None]),
        (Boolean, [True, False, True, None, False]),
        (Categorical, ["Я", "", None, "a", "a"]),
        (String, ["z", None, "y", "a"]),
        (Int64, [10, 20, 20, 40]),
        (Int64, [None] * 4),
        (Float64, []),
    ],
)
def test_tie_blocks(
    dtype: DType, values: list[CellValue], method: window.RankMethod, descending: bool
) -> None:
    check(
        DataFrame({"x": values}, schema={"x": dtype}),
        col("x").rank(method, descending),
        Float64 if method == "average" else Int64,
        ranks(values, method, descending),
    )


def test_windows_compose_with_row_expressions() -> None:
    x, y = col("x"), col("y")
    df = DataFrame({"x": [1, 3, None, 4], "y": [2, 1, 2, 2]})
    expr = (x + y).rolling_mean(3, 1)
    assert output_name(expr) == "x"
    check(df, expr, Float64, [3.0, 3.5, 3.5, 5.0])
    check(df, (x > 2).cast(Int64).rolling_sum(2, 1), Int64, [0, 1, 1, 1])
    result = df.with_columns((x.cum_sum() * 2).alias("run"))
    assert result.rows() == [(1, 2, 2), (3, 1, 8), (None, 2, None), (4, 2, 16)]
    assert df.rows() == [(1, 2), (3, 1), (None, 2), (4, 2)]


def test_windows_over_literals_broadcast_to_the_frame_height() -> None:
    df = DataFrame({"x": [1, 3, None, 4], "y": [2, 1, 2, 2]})
    check(df.select(), lit(3).shift(-1), Int64, [3, 3, 3, None])
    check(df, lit(None).cast(Float64).rolling_sum(2, 0), Float64, [0.0] * 4)
    check(df, lit(4).rank(), Float64, [2.5] * 4)


@pytest.mark.parametrize(
    "node",
    [
        pytest.param((col("x") + col("y")).rolling_mean(3, 1), id="rolling"),
        pytest.param(col("x").cum_sum(), id="cumulative"),
        pytest.param(col("x").rank(), id="rank"),
        pytest.param(col("x").shift(1), id="shift"),
        pytest.param(col("x").sum().over("y"), id="over"),
    ],
)
def test_window_nodes_are_frozen_row_expressions(node: Expr) -> None:
    assert root_aggregation(node) is None
    with pytest.raises(TypeError, match="^the truth value of an Expr is ambiguous$"):
        bool(node)
    with pytest.raises(FrozenInstanceError):
        node.operand = col("x")  # type: ignore[attr-defined]
    assert not hasattr(node, "__dict__")


@pytest.mark.parametrize(
    ("build", "error", "message"),
    [
        pytest.param(
            lambda: col("x").rolling_sum(True),
            TypeError,
            "window_size and min_periods must be built-in integers",
            id="boolean-window-size",
        ),
        pytest.param(
            lambda: col("x").rolling_min(3, False),
            TypeError,
            "window_size and min_periods must be built-in integers",
            id="boolean-min-periods",
        ),
        pytest.param(
            lambda: col("x").rolling_max(0),
            ValueError,
            "window_size must be positive",
            id="zero-window-size",
        ),
        pytest.param(
            lambda: col("x").rolling_mean(-1),
            ValueError,
            "window_size must be positive",
            id="negative-window-size",
        ),
        pytest.param(
            lambda: col("x").rolling_sum(2, -1),
            ValueError,
            "min_periods must be between zero and window_size",
            id="negative-min-periods",
        ),
        pytest.param(
            lambda: col("x").rolling_sum(2, 3),
            ValueError,
            "min_periods must be between zero and window_size",
            id="min-periods-above-window",
        ),
        pytest.param(
            lambda: col("x").rank("random"),  # type: ignore[arg-type]
            ValueError,
            "unsupported ranking method: 'random'",
            id="unknown-rank-method",
        ),
        pytest.param(
            lambda: col("x").rank(descending=1),  # type: ignore[arg-type]
            TypeError,
            "descending must be a bool",
            id="nonboolean-rank-direction",
        ),
        pytest.param(
            lambda: col("x").shift(False),
            TypeError,
            "shift offset must be a built-in integer",
            id="boolean-shift-offset",
        ),
        pytest.param(
            lambda: col("x").over("k"),
            ShapeError,
            "over requires a root aggregation or window operation",
            id="row-local-over-root",
        ),
        pytest.param(
            lambda: col("x").sum().over(),
            ValueError,
            "over requires at least one grouping key",
            id="over-without-keys",
        ),
        pytest.param(
            lambda: col("x").sum().over(2),  # type: ignore[arg-type]
            TypeError,
            "grouping keys must be strings or expressions",
            id="nonexpression-over-key",
        ),
    ],
)
def test_invalid_parameters(
    build: Callable[[], Expr], error: type[Exception], message: str
) -> None:
    assert_fails(build, error, message)


def test_context_errors_and_types() -> None:
    x = col("x")
    df = DataFrame(schema={"x": Boolean})
    for expr, message in (
        (x.rolling_sum(1), "sum requires a numeric operand, got Boolean"),
        (x.rolling_mean(1), "mean requires a numeric operand, got Boolean"),
        (x.cum_sum(), "sum requires a numeric operand, got Boolean"),
        (lit(None).shift(0), "an untyped null needs a dtype to broadcast"),
    ):
        with pytest.raises(SchemaError) as caught:
            df.select(expr)
        assert str(caught.value) == message
    assert_fails(
        lambda: df.select(x.len().over("missing")),
        ColumnNotFoundError,
        "column not found: 'missing'",
        df,
    )
    assert_fails(
        lambda: df.group_by("x").agg(x.rank().alias("rank")),
        ShapeError,
        "expected an aggregate at the root of the expression",
        df,
    )


@pytest.mark.parametrize("op", ["rolling_sum", "rolling_mean", "rolling_min", "rolling_max"])
def test_rolling_rejects_missing_operand(op: str) -> None:
    frame = DataFrame({"x": [1, None, 2]})
    expr = getattr(col("missing"), op)(2)
    assert_fails(
        lambda: frame.select(expr), ColumnNotFoundError, "column not found: 'missing'", frame
    )


@pytest.mark.parametrize("op", ["cum_sum", "cum_min", "cum_max"])
def test_cumulative_rejects_missing_operand(op: str) -> None:
    frame = DataFrame({"x": [1, None, 2]})
    expr = getattr(col("missing"), op)()
    assert_fails(
        lambda: frame.select(expr), ColumnNotFoundError, "column not found: 'missing'", frame
    )


@pytest.mark.parametrize(
    "expr",
    [
        col("x").sum().alias("total").over("city"),
        col("x").sum().over("city").alias("total"),
    ],
    ids=["alias-before-over", "alias-after-over"],
)
def test_over_preserves_alias(expr: Expr) -> None:
    df = DataFrame({"city": ["Kyiv", "Lviv", "Kyiv"], "x": [1, 7, 2]})
    assert df.select(expr).equals(DataFrame({"total": [3, 7, 3]}))
    assert df.with_columns(expr).equals(
        DataFrame({"city": ["Kyiv", "Lviv", "Kyiv"], "x": [1, 7, 2], "total": [3, 7, 3]})
    )


OVER_REDUCTIONS = [
    "sum",
    "min",
    "max",
    "mean",
    "std",
    "var",
    "first",
    "last",
    "n_unique",
    "count",
    "len",
]


REDUCTION_KEYS: list[CellValue] = [nan, None, nan, -0.0, None, 0.0, nan, nan]
REDUCTION_LABELS: list[CellValue] = ["b", "a", "b", "x", "a", "x", "a", "b"]
REDUCTION_VALUES: list[CellValue] = [2, None, 4, 1, None, 9, 6, None]


def reduction_partitions() -> DataFrame:
    return DataFrame(
        {"k": REDUCTION_KEYS, "c": REDUCTION_LABELS, "x": REDUCTION_VALUES},
        schema={"c": Categorical},
    )


@pytest.mark.parametrize("op", OVER_REDUCTIONS)
def test_over_reduction_matches_each_partition(op: str) -> None:
    df = reduction_partitions()
    before = frame_snapshot(df)
    keys, labels, values = REDUCTION_KEYS, REDUCTION_LABELS, REDUCTION_VALUES
    partitions = [(order(k), c) for k, c in zip(keys, labels, strict=True)]
    expected = []
    for key in partitions:
        observations = [
            2 * integer(v) if v is not None else None
            for k, v in zip(partitions, values, strict=True)
            if k == key
        ]
        valid = [v for v in observations if v is not None]
        reductions = {
            "sum": sum(valid),
            "min": min(valid, default=None),
            "max": max(valid, default=None),
            "mean": sum(valid) / len(valid) if valid else None,
            "var": variance(valid) if len(valid) > 1 else None,
            "std": stdev(valid) if len(valid) > 1 else None,
            "first": observations[0],
            "last": observations[-1],
            "count": len(valid),
            "len": len(observations),
            "n_unique": len(set(observations)),
        }
        expected.append(reductions[op])
    expr = getattr(col("x") * 2, op)().alias("inside").over(col("k"), "c").alias("out")
    dtype = Float64 if op in ("mean", "std", "var") else Int64
    check(df, expr, dtype, expected)
    check(df.head(0), expr, dtype, [])
    assert df.select(expr).columns == ["out"]
    assert df.equals(reduction_partitions())
    assert frame_snapshot(df) == before


def test_over_a_computed_null_key() -> None:
    df = reduction_partitions()
    before = frame_snapshot(df)
    check(df, lit(1).sum().over(col("x").is_null()), Int64, [5, 3, 5, 5, 3, 5, 5, 3])
    assert frame_snapshot(df) == before


VALUES: dict[DType, st.SearchStrategy[CellValue]] = {
    Int64: INT_SAMPLES,
    Float64: FLOAT_SAMPLES,
    Boolean: st.booleans(),
    String: st.sampled_from(["", "Lviv", "猫"]),
    Categorical: st.sampled_from(["b", "a", "猫"]),
}


def window_size(data: st.DataObject, count: int) -> int:
    mode = data.draw(st.integers(0, 7))
    if count == 0:
        return data.draw(st.integers(1, 12))
    if mode == 0:
        return count
    if mode == 1 and count < 18:
        return data.draw(st.integers(count + 1, min(18, count + 3)))
    return data.draw(st.integers(1, max(1, count - 1)))


@pytest.mark.parametrize("dtype", list(DType))
@settings(deadline=None)
@given(data=st.data(), offset=st.integers(-20, 20))
def test_properties(dtype: DType, data: st.DataObject, offset: int) -> None:
    count = data.draw(boundary_size(18))
    samples = data.draw(st.lists(st.none() | VALUES[dtype], min_size=count, max_size=count))
    size = window_size(data, count)
    minimum = data.draw(st.integers(0, size) | st.sampled_from([0, 1, size]))
    check_window_case(dtype, samples, size, minimum, offset, descending=data.draw(st.booleans()))


def check_window_case(
    dtype: DType, values: list[CellValue], size: int, minimum: int, offset: int, *, descending: bool
) -> None:
    df = DataFrame({"x": values, "id": range(len(values))}, schema={"x": dtype, "id": Int64})
    before = frame_snapshot(df)
    x = col("x")
    ops = ("min", "max", "sum", "mean") if dtype.is_numeric else ("min", "max")
    for op in ops:
        expected_dtype = Float64 if op == "mean" else dtype
        expected = [
            reference(values[max(0, i - size + 1) : i + 1], op, minimum) for i in range(len(values))
        ]
        if dtype is Float64 and op == "sum":
            expected = [0.0 if type(value) is int and value == 0 else value for value in expected]
        check_window_output(
            df, getattr(x, "rolling_" + op)(size, minimum), expected_dtype, expected
        )
        if op != "mean":
            prefix = [
                None if v is None else reference(values[: i + 1], op, 1)
                for i, v in enumerate(values)
            ]
            check_window_output(df, getattr(x, "cum_" + op)(), dtype, prefix)
    for method in METHODS:
        check(
            df,
            x.rank(method, descending),
            Float64 if method == "average" else Int64,
            ranks(values, method, descending),
        )
    indices = range(len(values))
    check(
        df,
        x.shift(offset),
        dtype,
        [values[i - offset] if 0 <= i - offset < len(values) else None for i in indices],
    )
    check(
        df,
        x.shift(offset).shift(-offset),
        dtype,
        [values[i] if 0 <= i + offset < len(values) else None for i in indices],
    )
    check(
        df,
        col("id").sum().over(x),
        Int64,
        [sum(j for j in indices if order(values[i]) == order(values[j])) for i in indices],
    )
    assert frame_snapshot(df) == before
    assert list(map(logical_value, df["x"].to_list())) == list(map(logical_value, values))


def check_window_output(df: DataFrame, expr: Expr, dtype: DType, expected: list[CellValue]) -> None:
    if dtype is Int64 and any(
        type(value) is int and not INT64_MIN <= value <= INT64_MAX for value in expected
    ):
        with pytest.raises(ComputeError, match="^Int64 overflow$"):
            df.select(expr)
        return
    result = df.select(expr)
    assert result.shape == (df.height, 1)
    assert result.schema == {"x": dtype}
    assert list(map(logical_value, result["x"].to_list())) == list(map(logical_value, expected))


@pytest.mark.parametrize(
    ("dtype", "samples", "size", "minimum"),
    [
        (Int64, [INT64_MAX, INT64_MAX, -INT64_MAX, INT64_MIN, None, 1] * 3, 3, 1),
        (
            Float64,
            [float_info.max, ulp(0.0), -float_info.max, inf, -inf, nan, -0.0, 0.0, None] * 2,
            3,
            0,
        ),
        (Int64, [INT64_MIN, None, INT64_MAX], 6, 4),
    ],
    ids=["maximum-int-sliding", "maximum-float-sliding", "oversized"],
)
def test_window_boundary_cases(
    dtype: DType, samples: list[CellValue], size: int, minimum: int
) -> None:
    check_window_case(dtype, samples, size, minimum, 2, descending=True)


def test_polars_differential() -> None:
    data: dict[str, list[CellValue]] = {
        "x": [2, None, 4, 2, 1, 7, None, 4],
        "k": ["a", "b", None, "b", "a", "a", "b", None],
    }
    df = DataFrame(data)
    oracle = pl.DataFrame(data)
    x, p = col("x"), pl.col("x")
    pairs = [(x.shift(-2), p.shift(-2)), (x.sum().over("k"), p.sum().over("k"))]
    for op in ("sum", "mean", "min", "max"):
        pairs.append(
            (getattr(x, "rolling_" + op)(3, 1), getattr(p, "rolling_" + op)(3, min_samples=1))
        )
        if op != "mean":
            pairs.append((getattr(x, "cum_" + op)(), getattr(p, "cum_" + op)()))
    pairs.extend((x.rank(method, True), p.rank(method, descending=True)) for method in METHODS)
    for expr, ref in pairs:
        result = df.select(expr)
        assert result["x"].to_list() == oracle.select(ref).to_series().to_list()


def test_large_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    length, size = 6000, 1800
    values = [None if i % 5 == 0 else (i % 113) - 56 for i in range(length)]
    keys = [i % 137 for i in range(length)]
    df = DataFrame({"x": values, "k": keys})
    x = col("x")
    reads = 0
    original_get = Column.get

    def counted(column: Column, i: int) -> CellValue:
        nonlocal reads
        reads += 1
        return original_get(column, i)

    monkeypatch.setattr(Column, "get", counted)
    for op in ("min", "max", "sum", "mean"):
        reads = 0
        result = df.select(getattr(x, "rolling_" + op)(size, 1))["x"]
        assert reads <= 5 * length
        for i in (1, size - 1, size, length - 1):
            assert result[i] == reference(values[max(0, i - size + 1) : i + 1], op, 1)
    grouped = df.select(x.sum().over("k"))["x"]
    ranked = df.select(x.rank("dense"))["x"]
    prefix = df.select(x.cum_sum())["x"]
    distinct = sorted({v for v in values if v is not None})
    for i in (0, 2, 57, 2048, length - 1):
        assert grouped[i] == sum(
            v for k, v in zip(keys, values, strict=True) if k == keys[i] and v is not None
        )
        value = values[i]
        if value is None:
            assert ranked[i] is prefix[i] is None
        else:
            assert ranked[i] == distinct.index(value) + 1
            assert prefix[i] == sum(v for v in values[: i + 1] if v is not None)


@pytest.mark.parametrize(
    ("dtype", "values"),
    [
        (Boolean, [True, None, False]),
        (String, ["Ї", None, ""]),
        (Categorical, ["z", None, "a"]),
        (Int64, [3, None, 1]),
        (Float64, [nan, None, -0.0]),
    ],
)
def test_shift_boundaries(dtype: DType, values: list[CellValue]) -> None:
    df = DataFrame({"x": values}, schema={"x": dtype})
    for offset in (-(10**100), -3, -1, 0, 1, 3, 10**100):
        check(
            df,
            col("x").shift(offset),
            dtype,
            [
                values[i - offset] if 0 <= i - offset < len(values) else None
                for i in range(len(values))
            ],
        )
        check(df.head(0), col("x").shift(offset), dtype, [])


@pytest.mark.parametrize("dtype", [String, Categorical])
def test_text_extrema_expire_in_logical_order(dtype: DType) -> None:
    df = DataFrame({"x": ["я", "b", "b", None, "a", "猫", None]}, schema={"x": dtype})
    x = col("x")
    check(df, x.rolling_min(2, 1), dtype, ["я", "b", "b", "b", "a", "a", "猫"])
    check(df, x.rolling_max(2, 1), dtype, ["я", "я", "b", "b", "a", "猫", "猫"])
    check(df, x.cum_min(), dtype, ["я", "b", "b", None, "a", "a", None])
    check(df, x.cum_max(), dtype, ["я", "я", "я", None, "я", "猫", None])


def test_h1_window_inside_over_restarts_in_each_group() -> None:
    df = DataFrame({"k": ["x", "x", "y", "y"], "a": [1, 2, 10, 20]})
    assert df.select(col("a").shift(1).sum().over("k")).rows() == [(1,), (1,), (10,), (10,)]


BOOLEAN_FRAME: dict[str, list[CellValue]] = {"k": [1, 1, 1, 1], "b": [True, None, False, True]}


@pytest.mark.parametrize(
    ("reduce", "position"),
    [
        pytest.param(lambda df: df["b"].max(), -1, id="series-max"),
        pytest.param(lambda df: df["b"].min(), 0, id="series-min"),
        pytest.param(lambda df: df.select(col("b").max()).rows()[0][0], -1, id="select-max"),
        pytest.param(
            lambda df: df.group_by("k").agg(col("b").min()).rows()[0][1], 0, id="group-by-min"
        ),
        pytest.param(
            lambda df: df.select(col("b").max().over("k")).rows()[0][0], -1, id="over-max"
        ),
        pytest.param(lambda df: df.select(col("b").cum_max()).rows()[-1][0], -1, id="cum-max"),
        pytest.param(
            lambda df: df.select(col("b").rolling_min(4, 1)).rows()[-1][0], 0, id="rolling-min"
        ),
    ],
)
def test_h4_boolean_extrema_follow_the_sort_order(
    reduce: Callable[[DataFrame], object], position: int
) -> None:
    df = DataFrame(BOOLEAN_FRAME)
    ordered = [v for v in df["b"].sort().to_list() if v is not None]
    assert ordered == [False, True, True]
    assert reduce(df) is ordered[position]


def test_h4_boolean_comparison_follows_the_sort_order() -> None:
    check(DataFrame(BOOLEAN_FRAME), col("b") < lit(True), Boolean, [False, None, True, False])


@pytest.mark.parametrize(
    ("compare", "expected"),
    [
        pytest.param(operator.lt, [True, False, None, False, False], id="lt"),
        pytest.param(operator.le, [True, False, None, True, True], id="le"),
        pytest.param(operator.gt, [False, True, None, False, False], id="gt"),
        pytest.param(operator.ge, [False, True, None, True, True], id="ge"),
    ],
)
def test_boolean_ordering_comparisons(compare: Callable, expected: list[bool | None]) -> None:
    df = DataFrame(
        {"b": [False, True, None, True, False], "other": [True, False, True, True, False]}
    )
    result = compare(df["b"], df["other"])
    assert result.dtype is Boolean
    assert result.to_list() == expected
    check(df, compare(col("b"), col("other")), Boolean, expected)


@pytest.mark.parametrize(
    "values",
    [
        pytest.param([False, False], id="false-only"),
        pytest.param([True, True], id="true-only"),
        pytest.param([True, False, True], id="mixed"),
        pytest.param([None, True, None, False, True], id="nullable"),
        pytest.param([None, None], id="all-null"),
        pytest.param([], id="empty"),
    ],
)
@pytest.mark.parametrize("op", ["min", "max"])
def test_boolean_extrema(values: list[bool | None], op: str) -> None:
    df = DataFrame({"k": [1] * len(values), "b": values}, schema={"k": Int64, "b": Boolean})
    b = col("b")
    expr = getattr(b, op)()
    expected = reference(values, op, 0)
    assert getattr(df["b"], op)() is expected
    check(df, expr, Boolean, [expected] * len(values))
    check(df, expr.over("k"), Boolean, [expected] * len(values))
    for aggregate in (expr, getattr(b.shift(0), op)()):
        grouped = df.group_by("k").agg(aggregate)["b"]
        assert grouped.dtype is Boolean
        assert grouped.to_list() == ([expected] if values else [])
    check(
        df,
        getattr(b, f"cum_{op}")(),
        Boolean,
        [None if v is None else reference(values[: i + 1], op, 0) for i, v in enumerate(values)],
    )
    check(
        df,
        getattr(b, f"rolling_{op}")(2, 1),
        Boolean,
        [reference(values[max(0, i - 1) : i + 1], op, 1) for i in range(len(values))],
    )
    assert df["b"].to_list() == values


def test_boolean_sort_and_rank_preserve_tie_order_and_nulls() -> None:
    df = DataFrame({"b": [True, None, False, True, False], "id": range(5)})
    assert df.sort("b", nulls_last=True).rows() == [
        (False, 2),
        (False, 4),
        (True, 0),
        (True, 3),
        (None, 1),
    ]
    check(df, col("b").rank("ordinal"), Int64, [3, None, 1, 4, 2])


@pytest.mark.parametrize(
    ("build", "message"),
    [
        pytest.param(lambda b: b + 1, "expected numeric dtype, got Boolean", id="add"),
        pytest.param(lambda b: b - 1, "expected numeric dtype, got Boolean", id="subtract"),
        pytest.param(lambda b: b * 1, "expected numeric dtype, got Boolean", id="multiply"),
        pytest.param(lambda b: b / 1, "expected numeric dtype, got Boolean", id="divide"),
        pytest.param(operator.neg, "expected numeric dtype, got Boolean", id="negate"),
        pytest.param(lambda b: b.sum(), "sum requires a numeric operand, got Boolean", id="sum"),
        pytest.param(lambda b: b.mean(), "mean requires a numeric operand, got Boolean", id="mean"),
        pytest.param(lambda b: b.var(), "var requires a numeric operand, got Boolean", id="var"),
        pytest.param(lambda b: b.std(), "std requires a numeric operand, got Boolean", id="std"),
        pytest.param(lambda b: b < 1, "cannot compare Boolean with Int64", id="mixed-comparison"),
    ],
)
def test_boolean_numeric_rejections_preserve_input(build: Callable, message: str) -> None:
    df = DataFrame(BOOLEAN_FRAME)
    series = df["b"]
    for run in (lambda: build(series), lambda: df.select(build(col("b")))):
        with pytest.raises(SchemaError, match=f"^{message}$"):
            run()
        assert df.equals(DataFrame(BOOLEAN_FRAME))
        assert series.to_list() == BOOLEAN_FRAME["b"]


def test_rank_accepts_exactly_the_documented_methods() -> None:
    documented = {"average", "min", "max", "dense", "ordinal"}
    candidates = [*sorted(documented), "first", "random", "Average", "MIN", "", "dense "]
    accepted = set()
    for method in candidates:
        try:
            col("x").rank(method)  # type: ignore[arg-type]
        except ValueError as error:
            assert str(error) == f"unsupported ranking method: {method!r}"
        else:
            accepted.add(method)
    assert accepted == documented


@pytest.mark.parametrize("op", ["count", "len", "n_unique", "std", "var", "first", "last"])
def test_rolling_rejects_operations_without_a_window_state(op: str) -> None:
    with pytest.raises(ValueError, match=f"^unsupported rolling operation: '{op}'$"):
        window.rolling(Column([1, 2], Int64), op, 1, None)  # type: ignore[arg-type]
