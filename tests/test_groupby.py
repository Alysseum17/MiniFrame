from collections.abc import Callable, Mapping, Sequence
from decimal import localcontext
from math import copysign, inf, isclose, isnan, nan, sqrt, ulp
from sys import float_info

import duckdb
import polars as pl
import pytest
from helpers import assert_fails, assert_frame_consistent, number
from hypothesis import example, given, settings
from hypothesis import strategies as st
from strategies import FLOAT_SAMPLES, INT_SAMPLES, frame_snapshot, logical_value, sized_lists
from test_reduction_contract import assert_value as assert_reduction_value
from test_reduction_contract import model as reduction_model

import miniframe.eval as evaluation
import miniframe.frame as frame_module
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
from miniframe.eval import Value


def test_all_reductions_and_schema() -> None:
    df = DataFrame({"k": ["c", "b", "c", None, "c", "c"], "v": [None, None, 2, 4, 6, None]})
    v = col("v")
    result = df.group_by("k").agg(
        v.sum(),
        v.mean().alias("avg"),
        v.min().alias("min"),
        v.max().alias("max"),
        v.len().alias("len"),
        v.count().alias("count"),
        v.n_unique().alias("distinct"),
        v.var().alias("var"),
        v.std().alias("std"),
        v.first().alias("first"),
        v.last().alias("last"),
    )
    assert list(result.schema.items()) == [
        ("k", String),
        ("v", Int64),
        ("avg", Float64),
        ("min", Int64),
        ("max", Int64),
        ("len", Int64),
        ("count", Int64),
        ("distinct", Int64),
        ("var", Float64),
        ("std", Float64),
        ("first", Int64),
        ("last", Int64),
    ]
    assert result.rows() == [
        ("c", 8, 4.0, 2, 6, 4, 2, 3, 8.0, sqrt(8), None, None),
        ("b", 0, None, None, None, 1, 0, 1, None, None, None, None),
        (None, 4, 4.0, 4, 4, 1, 1, 1, None, None, 4, 4),
    ]


def test_key_and_operand_evaluation(monkeypatch: pytest.MonkeyPatch) -> None:
    df = DataFrame({"p": [4, None, 2, 8], "q": [2, 5, 1, 3]})
    evaluate = evaluation.evaluate_expr
    calls: list[int] = []

    def trace(expr: Expr, columns: Mapping[str, Column], *, height: int) -> Value:
        assert columns is df._columns
        calls.append(id(expr))
        return evaluate(expr, columns, height=height)

    monkeypatch.setattr(evaluation, "evaluate_expr", trace)
    monkeypatch.setattr(frame_module, "evaluate_expr", trace)
    key = (col("p") >= 4).alias("big")
    revenue = col("p") * col("q")
    margin = col("p") - col("q")
    grouped = df.group_by(key)
    assert calls == []
    result = grouped.agg(revenue.sum().alias("old").alias("total"), margin.mean().alias("margin"))
    assert calls == list(map(id, (key, revenue, margin)))
    assert result.columns == ["big", "total", "margin"]
    assert result.rows() == [(True, 32, 3.5), (None, 0, None), (False, 2, 1.0)]
    assert df.rows() == [(4, 2), (None, 5), (2, 1), (8, 3)]


def test_nested_sum_repeats_the_group_total_on_every_group_row() -> None:
    df = DataFrame({"p": [4, None, 2, 8], "q": [2, 5, 1, 3]})
    result = df.group_by((col("p") >= 4).alias("big")).agg(col("q").sum().sum())
    assert result.rows() == [(True, 10), (None, 5), (False, 1)]


def test_composite_keys_and_representatives() -> None:
    df = DataFrame(
        {
            "c": ["Я", None, "Я", "a", "Я", None, "a", "Я"],
            "f": [nan, None, float("nan"), -0.0, -0.0, nan, 0.0, 0.0],
        },
        schema={"c": Categorical},
    )
    result = df.group_by("f", "c").agg(col("f").len().alias("n"))
    expected = DataFrame(
        {"f": [nan, None, -0.0, -0.0, nan], "c": ["Я", None, "a", "Я", None], "n": [2, 1, 2, 2, 1]},
        schema={"c": Categorical},
    )
    assert result.equals(expected)
    assert copysign(1, number(result["f"][2])) == -1
    assert df.group_by("f", "c").agg().equals(expected.drop("n"))
    assert df.group_by(lit(True)).agg(col("f").n_unique()).rows() == [(True, 3)]


@pytest.mark.parametrize("dtype", [String, Categorical])
def test_ordered_text_and_boolean(dtype: DType) -> None:
    df = DataFrame(
        {
            "k": [2, 1, 2, 1, 2],
            "s": ["🙂", None, "я", "", "я"],
            "b": [False, None, True, False, None],
        },
        schema={"s": dtype},
    )
    s, b = col("s"), col("b")
    result = df.group_by("k").agg(
        s.first(),
        s.last().alias("end"),
        s.min().alias("low"),
        s.max().alias("high"),
        s.n_unique().alias("n"),
        b.first(),
        b.last().alias("last"),
        b.count().alias("valid"),
        b.len().alias("rows"),
    )
    assert result.rows() == [
        (2, "🙂", "я", "я", "🙂", 2, False, None, 2, 3),
        (1, None, "", "", "", 2, None, False, 1, 2),
    ]
    assert [result.schema[n] for n in ("s", "end", "low", "high")] == [dtype] * 4


def test_empty_frame_aggregates_keep_the_output_schema() -> None:
    v = col("v")
    df = DataFrame(schema={"k": String, "v": Float64})
    result = df.group_by("k").agg(v.sum(), v.count().alias("n"), v.var().alias("var"))
    assert result.shape == (0, 4)
    assert list(result.schema.items()) == [
        ("k", String),
        ("v", Float64),
        ("n", Int64),
        ("var", Float64),
    ]


def test_scalar_key_and_operands_form_one_group_of_every_row() -> None:
    bare = DataFrame({"id": range(4)}).select()
    grouped = bare.group_by(lit(None).cast(Categorical).alias("key"))
    f = lit(None).cast(Float64)
    result = grouped.agg(f.sum().alias("sum"), f.mean().alias("mean"), f.len().alias("len"))
    assert result.rows() == [(None, 0.0, None, 4)]
    assert result.schema == {"key": Categorical, "sum": Float64, "mean": Float64, "len": Int64}


def test_aggregating_nothing_returns_the_keys() -> None:
    df = DataFrame(schema={"k": String, "v": Float64})
    assert df.group_by("k").agg().equals(df.select("k"))


@pytest.mark.parametrize(
    ("call", "error", "message"),
    [
        pytest.param(
            lambda d: d.group_by(),
            ValueError,
            "at least one grouping key is required",
            id="missing-grouping-keys",
        ),
        pytest.param(
            lambda d: d.group_by(1),
            TypeError,
            "grouping keys must be strings or expressions",
            id="integer-grouping-key",
        ),
        pytest.param(
            lambda d: d.group_by("missing").agg(),
            ColumnNotFoundError,
            "column not found: 'missing'",
            id="missing-column-key",
        ),
        pytest.param(
            lambda d: d.group_by("k", "k").agg(),
            SchemaError,
            "duplicate output name: 'k'",
            id="duplicate-keys",
        ),
        pytest.param(
            lambda d: d.group_by("k").agg(col("k").first()),
            SchemaError,
            "duplicate output name: 'k'",
            id="aggregation-shadows-key",
        ),
        pytest.param(
            lambda d: d.group_by("k").agg(col("b").count(), col("b").len()),
            SchemaError,
            "duplicate output name: 'b'",
            id="duplicate-aggregate-name",
        ),
        pytest.param(
            lambda d: d.group_by("k").agg("b"),
            TypeError,
            "expected an aggregate expression",
            id="string-aggregate",
        ),
        pytest.param(
            lambda d: d.group_by("k").agg((col("k") * 2).alias("x")),
            ShapeError,
            "expected an aggregate at the root of the expression",
            id="row-local-root",
        ),
        pytest.param(
            lambda d: d.group_by("k").agg(col("k").sum() + 1),
            ShapeError,
            "expected an aggregate at the root of the expression",
            id="nested-aggregate-root",
        ),
        pytest.param(
            lambda d: d.group_by("k").agg(col("missing").mean()),
            ColumnNotFoundError,
            "column not found: 'missing'",
            id="missing-aggregate-column",
        ),
        pytest.param(
            lambda d: d.group_by("k").agg(col("b").sum()),
            SchemaError,
            "sum requires a numeric operand, got Boolean",
            id="boolean-sum",
        ),
        pytest.param(
            lambda d: d.group_by(lit(None)).agg(),
            SchemaError,
            "an untyped null needs a dtype to broadcast",
            id="untyped-null-key",
        ),
        pytest.param(
            lambda d: d.group_by("k").agg(lit(None).first()),
            SchemaError,
            "an untyped null needs a dtype to broadcast",
            id="untyped-null-aggregate",
        ),
    ],
)
def test_errors_even_without_rows(
    call: Callable[[DataFrame], object], error: type[Exception], message: str
) -> None:
    frame = DataFrame(schema={"k": Int64, "b": Boolean})
    assert_fails(lambda: call(frame), error, message, frame)


@pytest.mark.parametrize(("limit", "step"), [(INT64_MAX, 1), (INT64_MIN, -1)])
def test_group_sum_checks_only_the_final_total(limit: int, step: int) -> None:
    df = DataFrame({"k": [0, 1, 0, 0], "v": [limit, -step, step, -step]})
    assert df.group_by("k").agg(col("v").sum()).rows() == [(0, limit), (1, -step)]
    with pytest.raises(ComputeError, match="^Int64 overflow$"):
        df.head(3).group_by("k").agg(col("v").sum())


@pytest.mark.parametrize(("limit", "step"), [(INT64_MAX, 1), (INT64_MIN, -1)])
def test_group_mean_never_overflows(limit: int, step: int) -> None:
    df = DataFrame({"k": [0, 1, 0, 0], "v": [limit, -step, step, -step]})
    assert df.group_by("k").agg(col("v").mean()).rows() == [(0, limit / 3), (1, -step)]
    assert df.head(3).group_by("k").agg(col("v").mean()).rows() == [
        (0, (limit + step) / 2),
        (1, -step),
    ]


def test_precision_and_nonfinite_values() -> None:
    largest = float_info.max
    samples = [
        [largest, largest],
        [largest, 1.0, -largest],
        [nan],
        [inf, -inf],
        [nan, 2.0],
        [-1e200, 1e200],
        [1e15, 1e15 + 0.25, 1e15 + 0.5],
        [inf, inf],
    ]
    data = [(k, xs[i]) for i in range(3) for k, xs in enumerate(samples) if i < len(xs)]
    df = DataFrame({"k": [k for k, _ in data], "v": [v for _, v in data]})
    v = col("v")
    with localcontext(prec=3):
        result = df.group_by("k").agg(
            v.sum(),
            v.mean().alias("avg"),
            v.var().alias("var"),
            v.std().alias("std"),
            v.min().alias("lo"),
            v.max().alias("hi"),
        )
    assert result["v"].to_list()[:2] == [inf, 1.0]
    assert result["avg"].to_list()[:2] == [largest, 1 / 3]
    assert result["var"].to_list()[:3] == [0.0, inf, None]
    assert result["std"][2] is None
    for i in (3, 4, 7):
        assert isnan(number(result["var"][i])) and isnan(number(result["std"][i]))
    for i in (2, 3, 4):
        assert isnan(number(result["v"][i])) and isnan(number(result["avg"][i]))
    assert result["lo"][4] == 2.0 and isnan(number(result["hi"][4]))
    assert result["var"][5] == inf
    assert isclose(number(result["std"][5]), sqrt(2) * 1e200, rel_tol=4 * ulp(1.0))
    assert result["var"][6] == 0.0625 and result["std"][6] == 0.25
    assert result["v"][7] == result["avg"][7] == inf


def test_many_interleaved_groups() -> None:
    n = 1009
    df = DataFrame({"k": list(range(n)) * 13, "v": range(13 * n)})
    result = df.group_by("k").agg(col("v").sum(), col("v").len().alias("n"))
    assert result.rows() == [(k, 13 * k + 78 * n, 13) for k in range(n)]
    assert df.head(n).group_by("k").agg(col("v").last()).equals(df.head(n))


def test_polars_and_duckdb() -> None:
    data: dict[str, list[CellValue]] = {
        "k": ["b", None, "a", "b", None, "a"],
        "v": [2, 4, None, 6, 4, None],
    }
    v = col("v")
    actual = (
        DataFrame(data)
        .group_by("k")
        .agg(v.sum(), v.n_unique().alias("n"), v.var().alias("var"))
        .rows()
    )
    p = pl.col("v")
    assert (
        actual
        == pl.DataFrame(data)
        .group_by("k", maintain_order=True)
        .agg(p.sum(), p.n_unique().alias("n"), p.var(ddof=1).alias("var"))
        .rows()
    )
    with duckdb.connect() as db:
        db.execute("create table samples (i integer, k varchar, v bigint)")
        db.executemany(
            "insert into samples values (?, ?, ?)",
            [(i, k, v) for i, (k, v) in enumerate(zip(data["k"], data["v"], strict=True))],
        )
        assert (
            actual
            == db.execute("""
            select k, coalesce(sum(v), 0),
                   count(distinct v) + max(case when v is null then 1 else 0 end),
                   var_samp(v)
            from samples group by k order by min(i)
        """).fetchall()
        )


type Row = tuple[float | None, bool | None, str | None, int | float | None]
type PartitionCase = tuple[DType, list[Row], int]


def key_of(row: Sequence[CellValue], width: int) -> tuple[object, ...]:
    return tuple("NaN" if isinstance(x, float) and isnan(x) else x for x in row[:width])


@st.composite
def partition_cases(draw: st.DrawFn) -> PartitionCase:
    dtype = draw(st.sampled_from((Int64, Float64)))
    rows = draw(
        sized_lists(
            st.tuples(
                st.none() | st.sampled_from([nan, -0.0, 0.0, -2.0, 4.0, inf, -inf]),
                st.none() | st.booleans(),
                st.none() | st.sampled_from(["", "猫", "a"]),
                st.none() | (INT_SAMPLES if dtype is Int64 else FLOAT_SAMPLES),
            ),
            40,
        )
    )
    return dtype, rows, draw(st.integers(1, 3))


INT_GROUP_EDGES: list[Row] = [
    (0.0, False, "a", INT64_MAX),
    (nan, True, "b", INT64_MIN),
    (-0.0, False, "a", INT64_MAX),
    (nan, True, "b", -1),
    (0.0, False, "a", -INT64_MAX),
    (nan, True, "b", 1),
    (None, None, None, 2**53 + 1),
    (None, None, None, None),
]
FLOAT_GROUP_EDGES: list[Row] = [
    (0.0, False, "a", float_info.max),
    (nan, True, "b", nan),
    (-0.0, False, "a", ulp(0.0)),
    (nan, True, "b", -inf),
    (0.0, False, "a", -float_info.max),
    (nan, True, "b", inf),
    (None, None, None, -0.0),
    (1.0, True, "c", float_info.min),
]


@settings(deadline=None)
@given(case=partition_cases())
@example(case=(Int64, INT_GROUP_EDGES * 5, 3))
@example(case=(Int64, INT_GROUP_EDGES, 2))
@example(case=(Float64, FLOAT_GROUP_EDGES, 2))
def test_partition_properties(case: PartitionCase) -> None:
    dtype, rows, width = case
    names = ["f", "b", "s", "v"]
    schema = dict(zip(names, (Float64, Boolean, String, dtype), strict=True))
    v = col("v")
    operations = ("len", "count", "n_unique", "first", "last", "min", "max", "mean", "var")
    result_types = (Int64, Int64, Int64, dtype, dtype, dtype, dtype, Float64, Float64)
    key_schema = {name: schema[name] for name in names[:width]}
    summaries = []
    for records in (rows, rows[::-1]):
        data = {name: [r[i] for r in records] for i, name in enumerate(names)}
        df = DataFrame(data, schema=schema)
        before = frame_snapshot(df)
        grouped = df.group_by(*key_schema)
        result = grouped.agg(*(getattr(v, op)().alias(op) for op in operations))
        groups: dict[tuple[object, ...], list[Row]] = {}
        for row in records:
            groups.setdefault(key_of(row, width), []).append(row)

        assert list(result.schema.items()) == [
            *key_schema.items(),
            *zip(operations, result_types, strict=True),
        ]
        assert result.shape == (len(groups), width + len(operations))
        assert_frame_consistent(result)
        assert result["len"].sum() == df.height
        summary = {}
        inputs: list[list[CellValue]] = []
        for (token, members), output in zip(groups.items(), result.rows(), strict=True):
            assert tuple(map(logical_value, output[:width])) == tuple(
                map(logical_value, members[0][:width])
            )
            values: list[CellValue] = [r[-1] for r in members]
            inputs.append(values)
            for op, actual in zip(operations, output[width:], strict=True):
                assert_reduction_value(actual, reduction_model(values, dtype, op), op)
            summary[token] = output[width : width + 3]
        summaries.append(summary)

        try:
            totals = [reduction_model(values, dtype, "sum") for values in inputs]
        except ComputeError:
            assert dtype is Int64
            with pytest.raises(ComputeError, match="^Int64 overflow$"):
                grouped.agg(v.sum())
        else:
            sums = grouped.agg(v.sum())
            assert list(sums.schema.items()) == [*key_schema.items(), ("v", dtype)]
            assert list(map(logical_value, sums["v"].to_list())) == list(map(logical_value, totals))
        assert frame_snapshot(df) == before
    assert summaries[0] == summaries[1]


@given(
    st.lists(
        st.tuples(st.booleans(), st.none() | st.sampled_from([INT64_MIN, -1, 0, 1, INT64_MAX])),
        max_size=25,
    )
)
def test_checked_sums(rows: list[tuple[bool, int | None]]) -> None:
    df = DataFrame(
        {"k": [k for k, _ in rows], "v": [v for _, v in rows]}, schema={"k": Boolean, "v": Int64}
    )
    expected = []
    for key in dict.fromkeys(k for k, _ in rows):
        values = [v for k, v in rows if k == key and v is not None]
        total = sum(values)
        if not INT64_MIN <= total <= INT64_MAX:
            with pytest.raises(ComputeError, match="^Int64 overflow$"):
                df.group_by("k").agg(col("v").sum())
            return
        expected.append((key, total))
    assert df.group_by("k").agg(col("v").sum()).rows() == expected


def test_h1_nested_reduction_inside_agg_is_computed_per_group() -> None:
    df = DataFrame({"k": ["x", "x", "y", "y"], "a": [1, 2, 10, 20]})
    result = df.group_by("k").agg((col("a") - col("a").mean()).sum().alias("centred"))
    assert result.rows() == [("x", 0.0), ("y", 0.0)]


def test_h1_window_inside_agg_restarts_in_each_group() -> None:
    df = DataFrame({"k": ["x", "x", "y", "y"], "a": [1, 2, 10, 20]})
    result = df.group_by("k").agg(
        col("a").cum_sum().max().alias("running"),
        col("a").shift(1).first().alias("previous"),
    )
    assert result.rows() == [("x", 3, None), ("y", 30, None)]


def assert_group_error(
    frame: DataFrame,
    keys: tuple[str | Expr, ...],
    exprs: tuple[Expr, ...],
    error: type[Exception],
    message: str,
    mode: str,
) -> None:
    if mode == "eager":
        assert_fails(lambda: frame.group_by(*keys).agg(*exprs), error, message, frame)
    else:
        query = frame.lazy().group_by(*keys).agg(*exprs)
        assert_fails(lambda: query.collect(optimize=mode == "optimized"), error, message, frame)


@pytest.mark.parametrize("mode", ["eager", "plain", "optimized"])
@pytest.mark.parametrize("data_first", [False, True], ids=["schema-first", "data-first"])
@pytest.mark.parametrize(
    ("invalid", "compute", "error", "message"),
    [
        pytest.param(
            col("s").cum_sum().max(),
            (col("i") * 2).sum(),
            SchemaError,
            "sum requires a numeric operand, got String",
            id="cumulative-and-product",
        ),
        pytest.param(
            col("zz").sum(),
            (col("i") + col("i")).sum(),
            ColumnNotFoundError,
            "column not found: 'zz'",
            id="missing-and-addition",
        ),
        pytest.param(
            col("s").cum_sum().max(),
            col("s").cast(Int64).sum(),
            SchemaError,
            "sum requires a numeric operand, got String",
            id="cumulative-and-cast",
        ),
        pytest.param(
            col("s").sum(),
            (col("i") * 2).sum(),
            SchemaError,
            "sum requires a numeric operand, got String",
            id="sum-and-product",
        ),
        pytest.param(
            col("s").sum(),
            col("i").sum(),
            SchemaError,
            "sum requires a numeric operand, got String",
            id="sum-and-final-overflow",
        ),
    ],
)
def test_group_schema_errors_precede_operand_computation(
    invalid: Expr, compute: Expr, error: type[Exception], message: str, data_first: bool, mode: str
) -> None:
    frame = DataFrame({"k": [0, 0], "i": [2**62, 2**62], "s": ["a", "b"]})
    bad, data = invalid.alias("invalid"), compute.alias("data")
    exprs = (data, bad) if data_first else (bad, data)
    assert_group_error(frame, ("k",), exprs, error, message, mode)


@pytest.mark.parametrize("reverse", [False, True], ids=["left", "right"])
@pytest.mark.parametrize(
    ("bad", "data", "error", "message"),
    [
        pytest.param(
            col("s").rolling_mean(2),
            col("i").cum_sum(),
            SchemaError,
            "mean requires a numeric operand, got String",
            id="contextual-windows",
        ),
        pytest.param(
            col("s").shift(1) - 1,
            col("i").sum(),
            SchemaError,
            "expected numeric dtype, got String",
            id="column-arithmetic",
        ),
        pytest.param(
            col("i") + True,
            col("s").cast(Int64),
            SchemaError,
            "expected a numeric operand, got bool",
            id="scalar-arithmetic",
        ),
        pytest.param(
            col("i").rank() == "s",
            col("i").sum(),
            SchemaError,
            "cannot compare Float64 with String",
            id="rank-comparison",
        ),
        pytest.param(
            ~col("s").first(),
            col("i").rolling_sum(2),
            SchemaError,
            "expected Boolean dtype, got String",
            id="nested-not",
        ),
        pytest.param(
            col("i").last().fill_null(False),
            col("s").cast(Int64),
            SchemaError,
            "Int64 cannot store bool at position 0",
            id="nested-fill",
        ),
        pytest.param(
            lit(None) + None,
            col("s").cast(Int64),
            SchemaError,
            "arithmetic on two untyped nulls requires a numeric dtype",
            id="null-arithmetic",
        ),
        pytest.param(
            lit(None).shift(1),
            col("i").cum_sum(),
            SchemaError,
            "an untyped null needs a dtype to broadcast",
            id="null-window",
        ),
        pytest.param(
            col("absent").shift(-1).rank("dense"),
            col("s").cast(Int64).min(),
            ColumnNotFoundError,
            "column not found: 'absent'",
            id="deep-reference",
        ),
        pytest.param(
            col("absent").min(),
            col("i").cast(Boolean),
            ColumnNotFoundError,
            "column not found: 'absent'",
            id="forbidden-cast-sibling",
        ),
    ],
)
def test_group_schema_error_in_sibling_subtree(
    bad: Expr, data: Expr, error: type[Exception], message: str, reverse: bool
) -> None:
    frame = DataFrame({"k": [None, 1, None], "i": [2**62, 0, 2**62], "s": ["bad", None, "x"]})
    expr = ((bad + data) if reverse else (data + bad)).first().alias("out")
    for mode in ("eager", "plain", "optimized"):
        assert_group_error(frame, ("k",), (expr,), error, message, mode)


def test_group_schema_errors_follow_argument_and_dependency_order() -> None:
    frame = DataFrame(schema={"k": Int64, "s": String})
    invalid = col("s").cum_sum().max()
    missing = col("missing")
    for mode in ("eager", "plain", "optimized"):
        for exprs in [(invalid, missing.min()), ((invalid + missing).first(),)]:
            assert_group_error(
                frame,
                ("k",),
                exprs,
                SchemaError,
                "sum requires a numeric operand, got String",
                mode,
            )
        for exprs in [(missing.min(), invalid), ((missing + invalid).first(),)]:
            assert_group_error(
                frame, ("k",), exprs, ColumnNotFoundError, "column not found: 'missing'", mode
            )


@pytest.mark.parametrize("empty", [False, True])
def test_forbidden_group_cast_preserves_compute_error(empty: bool) -> None:
    frame = DataFrame({"k": [1], "s": ["bad"], "i": [2**62]})
    if empty:
        frame = frame.head(0)
    forbidden = col("i").cast(Boolean)
    for mode in ("eager", "plain", "optimized"):
        for exprs in [
            ((col("i") * 2).sum().alias("data"), forbidden.first()),
            (forbidden.sum(),),
            ((forbidden | col("s").cast(Boolean)).first(),),
        ]:
            assert_group_error(
                frame, ("k",), exprs, ComputeError, "cannot cast Int64 to Boolean", mode
            )


def test_group_validation_keeps_key_select_and_over_error_order() -> None:
    frame = DataFrame({"k": [0], "i": [2**62], "s": ["x"]})
    data, bad = col("i") * 2, col("s").cum_sum()
    for mode in ("eager", "plain", "optimized"):
        assert_group_error(
            frame, (data.alias("key"),), (bad.max(),), ComputeError, "Int64 overflow", mode
        )
    assert_fails(lambda: frame.select(data, bad), ComputeError, "Int64 overflow", frame)
    assert_fails(
        lambda: frame.select(bad, data),
        SchemaError,
        "sum requires a numeric operand, got String",
        frame,
    )
    assert_fails(
        lambda: frame.select((data + bad).max().over("k")), ComputeError, "Int64 overflow", frame
    )


@given(
    rows=st.lists(
        st.tuples(st.sampled_from([None, 0, 1]), st.sampled_from([None, 0, 2**62])), max_size=8
    ),
    data_kind=st.sampled_from(["multiply", "cumulative", "nested-sum", "cast"]),
    invalid_kind=st.sampled_from(["missing", "sum", "boolean"]),
    nested=st.booleans(),
    reverse=st.booleans(),
    composite=st.booleans(),
)
def test_generated_group_schema_errors_precede_value_failures(
    rows: list[tuple[int | None, int | None]],
    data_kind: str,
    invalid_kind: str,
    nested: bool,
    reverse: bool,
    composite: bool,
) -> None:
    frame = DataFrame(
        {
            "k": [k for k, _ in rows],
            "i": [i for _, i in rows],
            "s": [None if i is None else "bad" for _, i in rows],
        },
        schema={"k": Int64, "i": Int64, "s": String},
    )
    keys: tuple[str | Expr, ...] = ("k", col("i").rank().alias("rank")) if composite else ("k",)
    data = {
        "multiply": col("i") * 2,
        "cumulative": col("i").cum_sum(),
        "nested-sum": col("i").sum(),
        "cast": col("s").cast(Int64),
    }[data_kind]
    bad, error, message = {
        "missing": (
            col("missing").rolling_max(2),
            ColumnNotFoundError,
            "column not found: 'missing'",
        ),
        "sum": (col("s").sum(), SchemaError, "sum requires a numeric operand, got String"),
        "boolean": (col("i") | False, SchemaError, "expected Boolean dtype, got Int64"),
    }[invalid_kind]
    left, right = (bad, data) if reverse else (data, bad)
    exprs = (
        ((left + right).first().alias("out"),)
        if nested
        else (left.max().alias("left"), right.min().alias("right"))
    )
    for mode in ("eager", "plain", "optimized"):
        assert_group_error(frame, keys, exprs, error, message, mode)


@pytest.mark.parametrize(
    ("operand", "message"),
    [
        pytest.param(lit(True) & None, "expected numeric dtype, got Boolean", id="known-null"),
        pytest.param(lit(False) & None, "expected a numeric operand, got bool", id="known-false"),
        pytest.param(
            ((lit(1) + 1) == 2) & None,
            "expected a numeric operand, got bool",
            id="null-decided-by-arithmetic",
        ),
    ],
)
def test_group_scalar_diagnostics_survive_constant_folding(operand: Expr, message: str) -> None:
    frame = DataFrame({"k": [1], "i": [1]})
    expr = (col("i") + operand).first().alias("out")
    for mode in ("eager", "plain", "optimized"):
        assert_group_error(frame, ("k",), (expr,), SchemaError, message, mode)


@pytest.mark.parametrize("value", [None, "x"])
def test_group_scalar_diagnostic_is_independent_of_group_values(value: str | None) -> None:
    frame = DataFrame({"k": [0], "i": [1], "s": [value]}, schema={"s": String})
    expr = (col("i") + col("s").first()).first().alias("out")
    for mode in ("eager", "plain", "optimized"):
        assert_group_error(
            frame, ("k",), (expr,), SchemaError, "expected a numeric operand, got str", mode
        )
