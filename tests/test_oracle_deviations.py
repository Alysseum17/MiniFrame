import re
from collections.abc import Callable, Iterator, Sequence
from math import inf, nan, sqrt, ulp
from pathlib import Path

import duckdb
import pandas as pd
import polars as pl
import pyarrow as pa
import pyarrow.compute as pc
import pytest
from strategies import result_value

import miniframe as mf
from miniframe import col, lit
from miniframe.dtype import INT64_MAX, INT64_MIN
from miniframe.ops.window import RankMethod


@pytest.fixture(scope="module")
def oracle_db() -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect(config={"threads": "1"}) as db:
        yield db


def result_rows(rows: Sequence[tuple[object, ...]]) -> list[tuple[object, ...]]:
    return [tuple(map(result_value, row)) for row in rows]


def expect_sql(
    db: duckdb.DuckDBPyConnection,
    query: str,
    expected: Sequence[tuple[object, ...]],
    *,
    names: Sequence[str] = (),
    types: Sequence[str] = (),
) -> None:
    result = db.sql(query)
    if names:
        assert result.columns == list(names)
    if types:
        assert list(map(str, result.types)) == list(types)
    assert result_rows(result.fetchall()) == result_rows(expected)


def null_join_keys(db: duckdb.DuckDBPyConnection) -> None:
    left: dict[str, list[mf.CellValue]] = {"k": [None, 1, 1], "l": [0, 1, 2]}
    right: dict[str, list[mf.CellValue]] = {"k": [None, 1], "r": [0, 1]}
    expected = [(1, 1), (2, 1)]
    assert mf.DataFrame(left).join(mf.DataFrame(right), on="k").select("l", "r").rows() == expected
    assert (
        pl.DataFrame(left)
        .join(pl.DataFrame(right), on="k", maintain_order="left")
        .select("l", "r")
        .rows()
    ) == expected
    expect_sql(
        db,
        """with lhs(k,l) as (values (null,0),(1,1),(1,2)), rhs(k,r) as (values (null,0),(1,1))
           select l,r from lhs inner join rhs using(k) order by l,r""",
        expected,
    )
    pandas = pd.DataFrame(left, dtype="Int64").merge(pd.DataFrame(right, dtype="Int64"), on="k")
    assert list(pandas[["l", "r"]].itertuples(index=False, name=None)) == [(0, 0), *expected]


def null_grouping_keys(db: duckdb.DuckDBPyConnection) -> None:
    data: dict[str, list[mf.CellValue]] = {"k": [None, 2, None, 2, 1], "a": [1, 1, 1, 1, 1]}
    expected = [(None, 2), (2, 2), (1, 1)]
    assert mf.DataFrame(data).group_by("k").agg(col("a").len()).rows() == expected
    assert (
        pl.DataFrame(data).group_by("k", maintain_order=True).agg(pl.col("a").len()).rows()
        == expected
    )
    expect_sql(
        db,
        """select k,count(*) from (values (null,0),(2,1),(null,2),(2,3),(1,4)) as t(k,i)
           group by k order by min(i)""",
        expected,
    )
    pandas = pd.DataFrame(data, dtype="Int64")
    assert pandas.groupby("k", sort=False).size().to_dict() == {2: 2, 1: 1}
    retained = pandas.groupby("k", sort=False, dropna=False).size()
    assert [(None if k is pd.NA else k, n) for k, n in retained.items()] == expected


def int64_overflow(db: duckdb.DuckDBPyConnection) -> None:
    step = 2**62
    p = pl.col("a")
    a = col("a")
    for values, prefixes, windows, wrap_prefixes, wrap_windows in (
        (
            [step, step, -step],
            [step, 2**63, step],
            [None, 2**63, 0],
            [step, INT64_MIN, step],
            [None, INT64_MIN, 0],
        ),
        (
            [-step, step, step],
            [-step, 0, step],
            [None, 0, 2**63],
            [-step, 0, step],
            [None, 0, INT64_MIN],
        ),
        (
            [INT64_MAX, 1],
            [INT64_MAX, 2**63],
            [None, 2**63],
            [INT64_MAX, INT64_MIN],
            [None, INT64_MIN],
        ),
    ):
        total = sum(values)
        frame = mf.DataFrame({"a": values, "k": [0] * len(values)})
        grouped = frame.group_by("k")
        if INT64_MIN <= total <= INT64_MAX:
            assert frame["a"].sum() == total
            assert grouped.agg(a.sum()).rows() == [(0, total)]
            wide = frame.select(a.rolling_sum(len(values)))
            assert wide.schema == {"a": mf.Int64}
            assert wide.rows() == [(None,)] * (len(values) - 1) + [(total,)]
        else:
            with pytest.raises(mf.ComputeError, match="^Int64 overflow$"):
                frame["a"].sum()
            with pytest.raises(mf.ComputeError, match="^Int64 overflow$"):
                grouped.agg(a.sum())
        for expr, exact in ((a.cum_sum(), prefixes), (a.rolling_sum(2), windows)):
            if 2**63 in exact:
                with pytest.raises(mf.ComputeError, match="^Int64 overflow$"):
                    frame.select(expr)
            else:
                result = frame.select(expr)
                assert result.schema == {"a": mf.Int64}
                assert result["a"].to_list() == exact

        oracle = pl.DataFrame({"a": values}, schema={"a": pl.Int64})
        reduction = oracle.select(p.sum())
        assert reduction.schema == {"a": pl.Int64}
        assert reduction.rows() == [(total if total <= INT64_MAX else INT64_MIN,)]
        running = oracle.select(p.cum_sum().alias("prefix"), p.rolling_sum(2).alias("window"))
        assert running.schema == {"prefix": pl.Int64, "window": pl.Int64}
        assert running.rows() == list(zip(wrap_prefixes, wrap_windows, strict=True))
        records = ",".join(f"({i},{v}::BIGINT)" for i, v in enumerate(values))
        expect_sql(
            db, f"select sum(a) from (values {records}) t(i,a)", [(total,)], types=["HUGEINT"]
        )
        expect_sql(
            db,
            f"""select sum(a) over (order by i),
                       case when i > 0 then sum(a) over (order by i rows 1 preceding) end
                from (values {records}) t(i,a) order by i""",
            list(zip(prefixes, windows, strict=True)),
            types=["HUGEINT", "HUGEINT"],
        )


def empty_and_all_null_sums(db: duckdb.DuckDBPyConnection) -> None:
    for dtype, polars_dtype, sql_dtype, sql_sum_type, zero in (
        (mf.Int64, pl.Int64, "BIGINT", "HUGEINT", 0),
        (mf.Float64, pl.Float64, "DOUBLE", "DOUBLE", 0.0),
    ):
        for samples in ([], [None, None]):
            series = mf.Series("a", samples, dtype=dtype)
            assert type(series.sum()) is type(zero) and series.sum() == zero
            assert (series.mean(), series.min(), series.max(), series.count()) == (
                None,
                None,
                None,
                0,
            )
            p = pl.col("a")
            result = pl.DataFrame({"a": samples}, schema={"a": polars_dtype}).select(
                p.sum(),
                p.mean().alias("mean"),
                p.min().alias("min"),
                p.max().alias("max"),
                p.count().alias("count"),
            )
            assert result.schema["a"] == polars_dtype
            assert result.rows() == [(zero, None, None, None, 0)]
            expect_sql(
                db,
                f"""select sum(a),avg(a),min(a),max(a),count(a)
                    from (select null::{sql_dtype} a from range({len(samples)})) t""",
                [(None, None, None, None, 0)],
                types=[sql_sum_type, "DOUBLE", sql_dtype, sql_dtype, "BIGINT"],
            )


def grouping_order(db: duckdb.DuckDBPyConnection) -> None:
    data: dict[str, list[mf.CellValue]] = {"k": ["z", "a", "z", "b"], "v": [1, 2, 3, 4]}
    expected = [("z", 4), ("a", 2), ("b", 4)]
    assert mf.DataFrame(data).group_by("k").agg(col("v").sum()).rows() == expected
    polars = pl.DataFrame(data)
    assert polars.group_by("k", maintain_order=True).agg(pl.col("v").sum()).rows() == expected
    assert sorted(polars.group_by("k").agg(pl.col("v").sum()).rows()) == sorted(expected)
    groups = "from (values (0,'z',1),(1,'a',2),(2,'z',3),(3,'b',4)) t(i,k,v) group by k"
    assert sorted(db.sql(f"select k,sum(v) {groups}").fetchall()) == sorted(expected)
    expect_sql(db, f"select k,sum(v) {groups} order by min(i)", expected)


def right_full_joins(db: duckdb.DuckDBPyConnection) -> None:
    lhs = {"l": [0, 1, 2, 3], "lk": [2, 1, 2, 9]}
    rhs = {"r": [0, 1, 2, 3, 4], "rk": [1, 2, 8, 2, 7]}
    matched = [(0, 2, 1), (0, 2, 3), (1, 1, 0), (2, 2, 1), (2, 2, 3)]
    right_only = [(None, 8, 2), (None, 7, 4)]
    expected_right = [*matched, *right_only]
    expected_full = [*matched, (3, 9, None), *right_only]
    right = mf.DataFrame(lhs).join(mf.DataFrame(rhs), left_on="lk", right_on="rk", how="right")
    full = mf.DataFrame(lhs).join(mf.DataFrame(rhs), left_on="lk", right_on="rk", how="full")
    assert right.columns == full.columns == ["l", "lk", "r"]
    assert right.rows() == expected_right
    assert full.rows() == expected_full

    left_oracle, right_oracle = pl.DataFrame(lhs), pl.DataFrame(rhs)
    polars_right = left_oracle.join(
        right_oracle, left_on="lk", right_on="rk", how="right", maintain_order="right_left"
    )
    assert polars_right.columns == ["l", "r", "rk"]
    assert polars_right.rows() == [
        (1, 0, 1),
        (0, 1, 2),
        (2, 1, 2),
        (None, 2, 8),
        (0, 3, 2),
        (2, 3, 2),
        (None, 4, 7),
    ]
    full_keys = [
        (0, 2, 1, 2),
        (0, 2, 3, 2),
        (1, 1, 0, 1),
        (2, 2, 1, 2),
        (2, 2, 3, 2),
        (3, 9, None, None),
        (None, None, 2, 8),
        (None, None, 4, 7),
    ]
    polars_full = left_oracle.join(
        right_oracle, left_on="lk", right_on="rk", how="full", maintain_order="left_right"
    )
    assert polars_full.columns == ["l", "lk", "r", "rk"]
    assert polars_full.rows() == full_keys
    coalesced = left_oracle.join(
        right_oracle,
        left_on="lk",
        right_on="rk",
        how="full",
        maintain_order="left_right",
        coalesce=True,
    )
    assert coalesced.columns == ["l", "lk", "r"]
    assert coalesced.rows() == expected_full

    sources = """with lhs(l,lk) as (values (0,2),(1,1),(2,2),(3,9)),
                      rhs(r,rk) as (values (0,1),(1,2),(2,8),(3,2),(4,7))"""
    expect_sql(
        db,
        f"{sources} select * from lhs full join rhs on lk=rk order by l nulls last,r nulls last",
        full_keys,
        names=["l", "lk", "r", "rk"],
    )
    for how, expected in (("right", expected_right), ("full", expected_full)):
        expect_sql(
            db,
            f"""{sources} select l,coalesce(lk,rk) as lk,r from lhs {how} join rhs on lk=rk
                order by l nulls last,r nulls last""",
            expected,
            names=["l", "lk", "r"],
        )


def nan_comparison_and_keys(db: duckdb.DuckDBPyConnection) -> None:
    data: dict[str, list[mf.CellValue]] = {"x": [nan, -0.0, nan, 0.0], "i": [0, 1, 2, 3]}
    a, p = col("x"), pl.col("x")
    frame, polars = mf.DataFrame(data), pl.DataFrame(data)
    assert frame.head(1).select((a == a).alias("eq"), (a > 1.0).alias("gt")).rows() == [
        (False, False)
    ]
    assert polars.head(1).select((p == p).alias("eq"), (p > 1.0).alias("gt")).rows() == [
        (True, True)
    ]
    expect_sql(db, "select x=x,x>1.0 from (values ('nan'::double)) t(x)", [(True, True)])
    arrow = pa.array([nan], type=pa.float64())
    assert pc.equal(arrow, arrow).to_pylist() == [False]
    assert pc.greater(arrow, 1.0).to_pylist() == [False]

    expected_groups = [(nan, 2), (-0.0, 2)]
    assert result_rows(frame.group_by("x").agg(col("i").len()).rows()) == result_rows(
        expected_groups
    )
    assert result_rows(
        polars.group_by("x", maintain_order=True).agg(pl.col("i").len()).rows()
    ) == result_rows(expected_groups)
    assert frame.unique(subset=["x"]).select("i").rows() == [(0,), (1,)]
    assert polars.unique(subset=["x"], maintain_order=True).select("i").rows() == [(0,), (1,)]
    sources = "with t(x,i) as (values ('nan'::DOUBLE,0),('-0.0'::DOUBLE,1),('nan'::DOUBLE,2),(0.0::DOUBLE,3))"
    expect_sql(
        db, f"{sources} select count(*),min(i) from t group by x order by min(i)", [(2, 0), (2, 1)]
    )

    expected_matches = [(0, 4), (1, 5), (2, 4), (3, 5)]
    right: dict[str, list[mf.CellValue]] = {"x": [nan, 0.0], "j": [4, 5]}
    assert frame.join(mf.DataFrame(right), on="x").select("i", "j").rows() == expected_matches
    assert (
        polars.join(pl.DataFrame(right), on="x", maintain_order="left").select("i", "j").rows()
        == expected_matches
    )
    expect_sql(
        db,
        f"""{sources}, r(x,j) as (values ('nan'::DOUBLE,4),(0.0::DOUBLE,5))
            select i,j from t join r using(x) order by i,j""",
        expected_matches,
    )


def distinct_null(db: duckdb.DuckDBPyConnection) -> None:
    samples = [1, None, 1, 2, None]
    assert mf.Series("a", samples, dtype=mf.Int64).n_unique() == 3
    assert pl.Series(samples, dtype=pl.Int64).n_unique() == 3
    expect_sql(db, "select count(distinct a) from (values (1),(null),(1),(2),(null)) t(a)", [(2,)])


GROUP_INPUT: dict[str, list[mf.CellValue]] = {"k": ["x", "y", "x", "x"], "a": [1, 10, 2, 3]}
SQL_GROUP_INPUT = "with t(i,k,a) as (values (0,'x',1),(1,'y',10),(2,'x',2),(3,'x',3))"


def scalar_broadcast(db: duckdb.DuckDBPyConnection) -> None:
    a, p = col("a"), pl.col("a")
    frame, polars = mf.DataFrame(GROUP_INPUT), pl.DataFrame(GROUP_INPUT)
    ours = (
        a.sum().sum().alias("nested"),
        lit(5).sum().alias("literal"),
        lit(1).len().alias("size"),
    )
    theirs = (
        p.sum().sum().alias("nested"),
        pl.lit(5).sum().alias("literal"),
        pl.lit(1).len().alias("size"),
    )
    assert frame.select(a.sum(), *ours).rows() == [(16, 64, 20, 4)] * 4
    assert polars.select(p.sum(), *theirs).rows() == [(16, 16, 5, 1)]
    assert frame.group_by("k").agg(a.sum(), *ours).rows() == [
        ("x", 6, 18, 15, 3),
        ("y", 10, 10, 5, 1),
    ]
    assert polars.group_by("k", maintain_order=True).agg(p.sum(), *theirs).rows() == [
        ("x", 6, 6, 5, 1),
        ("y", 10, 10, 5, 1),
    ]
    expect_sql(db, f"{SQL_GROUP_INPUT} select sum(a),sum(5),count(1) from t", [(16, 20, 4)])
    expect_sql(
        db,
        f"{SQL_GROUP_INPUT} select sum(a) over () from t order by i",
        [(16,)] * 4,
    )
    expect_sql(
        db,
        f"""{SQL_GROUP_INPUT}, w as (select i,k,sum(a) over(partition by k) as s from t)
            select k,max(s),sum(s),sum(5),count(1) from w group by k order by min(i)""",
        [("x", 6, 18, 15, 3), ("y", 10, 10, 5, 1)],
    )


def nested_group_context(db: duckdb.DuckDBPyConnection) -> None:
    a, p = col("a"), pl.col("a")
    frame, polars = mf.DataFrame(GROUP_INPUT), pl.DataFrame(GROUP_INPUT)
    with pytest.raises(mf.ShapeError, match="^over cannot be nested inside a grouped aggregate$"):
        frame.group_by("k").agg(a.sum().over("k").sum())
    with pytest.raises(mf.ShapeError, match="^over cannot be nested inside a grouped aggregate$"):
        frame.select(a.sum().over("k").sum().over("k"))
    with pytest.raises(mf.ShapeError, match="^over cannot be nested inside a partitioned window$"):
        frame.select(a.shift(1).over("k").shift(1).over("k"))
    with pytest.raises(mf.ShapeError, match="^over keys cannot contain an aggregation or over$"):
        frame.select(a.sum().over(a.sum()))
    with pytest.raises(mf.ShapeError, match="^over keys cannot contain an aggregation or over$"):
        frame.select(a.shift(1).over(a.sum()))
    assert polars.group_by("k", maintain_order=True).agg(p.sum().over("k").sum()).rows() == [
        ("x", 18),
        ("y", 10),
    ]
    assert polars.select(p.sum().over("k").sum().over("k")).rows() == [(18,), (10,), (18,), (18,)]
    assert polars.select(p.shift(1).over("k").shift(1).over("k")).rows() == [
        (None,),
        (None,),
        (None,),
        (1,),
    ]
    assert polars.select(p.sum().over(p.sum())).rows() == [(16,)] * 4
    assert polars.select(p.shift(1).over(p.sum())).rows() == [(None,), (1,), (10,), (2,)]
    with pytest.raises(duckdb.BinderException, match="window function calls cannot be nested"):
        db.sql(
            f"{SQL_GROUP_INPUT} select sum(sum(a) over(partition by k)) over(partition by k) from t"
        )
    with pytest.raises(
        duckdb.BinderException, match='column "a" must appear in the GROUP BY clause'
    ):
        db.sql(f"{SQL_GROUP_INPUT} select sum(a) over(partition by sum(a)) from t")
    expect_sql(
        db,
        f"""{SQL_GROUP_INPUT} select k,sum(sum(a)) over(partition by sum(a))
            from t group by k order by min(i)""",
        [("x", 6), ("y", 10)],
    )


def nan_extrema(db: duckdb.DuckDBPyConnection) -> None:
    a, p = col("a"), pl.col("a")
    series, polars_series = mf.Series("a", [1.0, nan]), pl.Series([1.0, nan])
    assert series.min() == polars_series.min() == polars_series.max() == 1.0
    assert result_value(series.max()) == result_value(nan)
    expect_sql(
        db,
        "select min(a),max(a) from (values (1.0::DOUBLE), ('nan'::DOUBLE)) t(a)",
        [(1.0, nan)],
    )

    data = {"a": [1.0, nan, 2.0]}
    ours = mf.DataFrame(data).select(
        a.cum_min().alias("cmin"),
        a.cum_max().alias("cmax"),
        a.rolling_min(2).alias("rmin"),
        a.rolling_max(2).alias("rmax"),
    )
    expected = [(1.0, 1.0, None, None), (1.0, nan, 1.0, nan), (1.0, nan, 2.0, nan)]
    assert result_rows(ours.rows()) == result_rows(expected)
    theirs = pl.DataFrame(data).select(
        p.cum_min().alias("cmin"),
        p.cum_max().alias("cmax"),
        p.rolling_min(2).alias("rmin"),
        p.rolling_max(2).alias("rmax"),
    )
    assert result_rows(theirs.rows()) == result_rows(
        [(1.0, 1.0, None, None), (1.0, 1.0, nan, nan), (1.0, 2.0, nan, nan)]
    )
    expect_sql(
        db,
        """select min(a) over (order by i),max(a) over (order by i),
                  case when i > 0 then min(a) over (order by i rows 1 preceding) end,
                  case when i > 0 then max(a) over (order by i rows 1 preceding) end
           from (values (0,1.0::DOUBLE),(1,'nan'::DOUBLE),(2,2.0::DOUBLE)) t(i,a) order by i""",
        expected,
    )
    for first in (-0.0, 0.0):
        zeros = mf.DataFrame({"a": [first, -first]})
        result = zeros.select(
            a.min().alias("min"),
            a.max().alias("max"),
            a.cum_min().alias("cmin"),
            a.cum_max().alias("cmax"),
            a.rolling_min(2).alias("rmin"),
            a.rolling_max(2).alias("rmax"),
        )
        expected_ties = [(first, first, first, first, None, None), (first,) * 6]
        assert result_rows(result.rows()) == result_rows(expected_ties)


def float_precision(db: duckdb.DuckDBPyConnection) -> None:
    magnitudes = [1e300, 1.5, -1e300]
    assert mf.Series("a", magnitudes).sum() == 1.5
    assert result_value(pl.Series(magnitudes).sum()) == result_value(0.0)
    expect_sql(
        db,
        """select sum(a order by i)
           from (values (0,1e300::DOUBLE),(1,1.5::DOUBLE),(2,-1e300::DOUBLE)) t(i,a)""",
        [(0.0,)],
        types=["DOUBLE"],
    )
    samples = [1e300, -1e300]
    expected = sqrt(2.0) * 1e300
    assert mf.Series("a", samples).std() == pytest.approx(expected, abs=ulp(expected), rel=0)
    assert pl.Series(samples).std() == inf
    expect_sql(
        db,
        "select stddev_samp(a) from (values (1e300::DOUBLE),(-1e300::DOUBLE)) t(a)",
        [(inf,)],
        types=["DOUBLE"],
    )


def expression_names(_: duckdb.DuckDBPyConnection) -> None:
    frame, polars = mf.DataFrame({"a": [3]}), pl.DataFrame({"a": [3]})
    for expr, oracle, name in (
        (col("a").alias("b") + 1, pl.col("a").alias("b") + 1, "b"),
        (lit(1) + col("a"), pl.lit(1) + pl.col("a"), "literal"),
    ):
        ours, theirs = frame.select(expr), polars.select(oracle)
        assert ours.columns == ["a"]
        assert theirs.columns == [name]
        assert ours.rows() == theirs.rows() == [(4,)]


def strict_casts(db: duckdb.DuckDBPyConnection) -> None:
    for source, target, oracle, sql, sql_type, polars_value, sql_value, message in (
        (
            1.5,
            mf.Int64,
            pl.Int64,
            "1.5::DOUBLE::BIGINT",
            "BIGINT",
            1,
            2,
            "Float64 to Int64 at position 0: expected a finite integral value",
        ),
        (
            2**53 + 1,
            mf.Float64,
            pl.Float64,
            "9007199254740993::BIGINT::DOUBLE",
            "DOUBLE",
            float(2**53),
            float(2**53),
            "Int64 to Float64 at position 0: integer loses precision in Float64",
        ),
        (
            "nan",
            mf.Float64,
            pl.Float64,
            "'nan'::DOUBLE",
            "DOUBLE",
            nan,
            nan,
            "String to Float64 at position 0: expected a decimal number",
        ),
        (
            "inf",
            mf.Float64,
            pl.Float64,
            "'inf'::DOUBLE",
            "DOUBLE",
            inf,
            inf,
            "String to Float64 at position 0: expected a decimal number",
        ),
        (
            "1e400",
            mf.Float64,
            pl.Float64,
            "'1e400'::DOUBLE",
            "DOUBLE",
            inf,
            inf,
            "String to Float64 at position 0: outside Float64 range",
        ),
        (
            "1e-400",
            mf.Float64,
            pl.Float64,
            "'1e-400'::DOUBLE",
            "DOUBLE",
            0.0,
            0.0,
            "String to Float64 at position 0: outside Float64 range",
        ),
    ):
        with pytest.raises(mf.ComputeError, match=f"^{message}$"):
            mf.Series("a", [source]).cast(target)
        result = pl.Series([source]).cast(oracle)
        assert result.dtype == oracle
        assert result_value(result.item()) == result_value(polars_value)
        expect_sql(db, f"select {sql}", [(sql_value,)], types=[sql_type])

    for token, reason in (
        ("invalid", "expected a decimal integer"),
        (str(INT64_MAX + 1), "outside Int64 range"),
    ):
        with pytest.raises(mf.ComputeError, match=f"^String to Int64 at position 0: {reason}$"):
            mf.Series("a", [token]).cast(mf.Int64)
        with pytest.raises(pl.exceptions.InvalidOperationError, match="conversion from"):
            pl.Series([token]).cast(pl.Int64)
        with pytest.raises(duckdb.ConversionException, match="Could not convert string"):
            db.sql("select ?::BIGINT", params=[token]).fetchall()


def cast_matrix(db: duckdb.DuckDBPyConnection) -> None:
    for samples, sql_rows in (
        ([True, False, None], [(1, 1.0, "true"), (0, 0.0, "false"), (None, None, None)]),
        ([], []),
    ):
        series = mf.Series("a", samples, dtype=mf.Boolean)
        integers = series.cast(mf.Int64)
        assert integers.dtype is mf.Int64
        assert integers.to_list() == [row[0] for row in sql_rows]
        with pytest.raises(mf.ComputeError, match="^cannot cast Boolean to Float64$"):
            series.cast(mf.Float64)
        with pytest.raises(mf.ComputeError, match="^cannot cast Boolean to String$"):
            series.cast(mf.String)
        oracle = pl.DataFrame({"b": samples}, schema={"b": pl.Boolean})
        b = pl.col("b")
        result = oracle.select(
            b.cast(pl.Int64).alias("i"), b.cast(pl.Float64).alias("f"), b.cast(pl.String).alias("s")
        )
        assert result.schema == {"i": pl.Int64, "f": pl.Float64, "s": pl.String}
        assert result.rows() == sql_rows
        condition = "" if samples else "where false"
        expect_sql(
            db,
            f"""select b::BIGINT,b::DOUBLE,b::VARCHAR
                from (values (0,true),(1,false),(2,null)) t(i,b) {condition} order by i""",
            sql_rows,
            types=["BIGINT", "DOUBLE", "VARCHAR"],
        )
    with pytest.raises(mf.ComputeError, match="^cannot cast Int64 to String$"):
        mf.Series("a", [3]).cast(mf.String)
    assert pl.Series([3], dtype=pl.Int64).cast(pl.String).to_list() == ["3"]
    assert mf.Series("a", ["x", None], dtype=mf.Categorical).cast(mf.String).to_list() == [
        "x",
        None,
    ]
    assert pl.Series(["x", None], dtype=pl.Categorical).cast(pl.String).to_list() == ["x", None]
    expect_sql(db, "select 3::BIGINT::VARCHAR, 'x'::ENUM('x','y')::VARCHAR", [("3", "x")])


def mixed_numeric_comparison(db: duckdb.DuckDBPyConnection) -> None:
    values: dict[str, list[mf.CellValue]] = {"i": [2**53 + 1], "f": [float(2**53)]}
    frame = mf.DataFrame(values, schema={"i": mf.Int64, "f": mf.Float64})
    actual = frame.select((col("i") == col("f")).alias("eq"), (col("i") > col("f")).alias("gt"))
    assert actual.rows() == [(False, True)]
    oracle = pl.DataFrame(values, schema={"i": pl.Int64, "f": pl.Float64})
    assert oracle.select(
        (pl.col("i") == pl.col("f")).alias("eq"), (pl.col("i") > pl.col("f")).alias("gt")
    ).rows() == [(True, False)]
    expect_sql(
        db,
        "select i=f, i>f from (values (9007199254740993::BIGINT,9007199254740992::DOUBLE)) t(i,f)",
        [(True, False)],
        types=["BOOLEAN", "BOOLEAN"],
    )


def partitioned_windows(db: duckdb.DuckDBPyConnection) -> None:
    data: dict[str, list[mf.CellValue]] = {
        "k": ["x", "y", "x", "x", "y"],
        "a": [2, 7, 1, 2, 7],
        "i": [0, 1, 2, 3, 4],
    }
    methods: tuple[RankMethod, ...] = ("average", "min", "max", "dense", "ordinal")
    frame = mf.DataFrame(data)
    actual = frame.select(
        "i",
        lit(1).cum_sum().over("k").alias("running"),
        *(col("a").rank(method).over("k").alias(method) for method in methods),
    )
    expected_ranks = [
        (2.5, 2, 3, 2, 2),
        (1.5, 1, 2, 1, 1),
        (1.0, 1, 1, 1, 1),
        (2.5, 2, 3, 2, 3),
        (1.5, 1, 2, 1, 2),
    ]
    assert list(actual.schema.values()) == [mf.Int64, mf.Int64, mf.Float64, *[mf.Int64] * 4]
    assert actual.rows() == [
        (i, counter, *ranks)
        for i, (counter, ranks) in enumerate(zip([1, 1, 2, 3, 2], expected_ranks, strict=True))
    ]
    oracle = pl.DataFrame(data).select(
        "i",
        pl.lit(1).cum_sum().over("k").alias("running"),
        *(pl.col("a").rank(method).over("k").alias(method) for method in methods),
    )
    assert [oracle.schema[method] for method in methods] == [pl.Float64, *[pl.UInt32] * 4]
    assert oracle.rows() == [(i, 1, *ranks) for i, ranks in enumerate(expected_ranks)]
    expect_sql(
        db,
        """select i,sum(1) over(partition by k order by i),rank() over(partition by k order by a),
                  dense_rank() over(partition by k order by a),row_number() over(partition by k order by a,i)
           from (values (0,'x',2),(1,'y',7),(2,'x',1),(3,'x',2),(4,'y',7)) t(i,k,a)
           order by i""",
        [(0, 1, 2, 2, 2), (1, 1, 1, 1, 1), (2, 2, 1, 1, 1), (3, 3, 2, 2, 3), (4, 2, 1, 1, 2)],
        types=["INTEGER", "HUGEINT", "BIGINT", "BIGINT", "BIGINT"],
    )


def positional_access(db: duckdb.DuckDBPyConnection) -> None:
    values = [10, 20, 30]
    series = mf.Series("a", values)
    with pytest.raises(IndexError, match="^row -1 out of range for length 3$"):
        _ = series[-1]
    with pytest.raises(IndexError, match=r"^slice \[1, 6\) out of range for length 3$"):
        series.slice(1, 5)
    polars = pl.Series(values)
    assert polars[-1] == 30 and polars.slice(1, 5).to_list() == [20, 30]
    pandas = pd.Series(values, dtype="Int64")
    assert pandas.iloc[-1] == 30 and pandas.iloc[1:6].to_list() == [20, 30]
    arrow = pa.array(values, type=pa.int64())
    assert arrow[-1].as_py() == 30 and arrow.slice(1, 5).to_pylist() == [20, 30]
    expect_sql(
        db, "select list_extract([10,20,30],-1), list_slice([10,20,30],2,6)", [(30, [20, 30])]
    )


def strict_fill_replacement(db: duckdb.DuckDBPyConnection) -> None:
    values: list[float | None] = [1.5, None]
    frame = mf.DataFrame({"f": values})
    for replacement in (1, True):
        with pytest.raises(mf.SchemaError) as failure:
            frame.select(col("f").fill_null(replacement))
        kind = type(replacement).__name__
        assert str(failure.value) == f"Float64 cannot store {kind} at position 0"
    assert frame.select(col("f").fill_null(1.0))["f"].to_list() == [1.5, 1.0]
    polars = pl.DataFrame({"f": values}).select(pl.col("f").fill_null(1))
    assert polars.schema == {"f": pl.Float64} and polars["f"].to_list() == [1.5, 1.0]
    assert pd.Series(values, dtype="Float64").fillna(1).to_list() == [1.5, 1.0]
    expect_sql(
        db,
        "select coalesce(f, 1) from (values (1, 1.5::double), (2, null)) t(i, f) order by i",
        [(1.5,), (1.0,)],
        types=["DOUBLE"],
    )


def single_group_over_comparison(db: duckdb.DuckDBPyConnection) -> None:
    keys: dict[str, list[mf.CellValue]] = {"k": ["z", "z"]}
    ours = (lit("z").first() == col("k").first().over("k")).alias("out")
    theirs = (pl.lit("z").first() == pl.col("k").first().over("k")).alias("out")
    assert mf.DataFrame(keys).select(ours).rows() == [(True,), (True,)]
    assert mf.DataFrame(keys).with_columns(ours).rows() == [("z", True), ("z", True)]
    polars = pl.DataFrame(keys)
    assert polars.lazy().select(theirs).collect().rows() == [(True,), (True,)]
    assert polars.lazy().with_columns(theirs).collect().rows() == [("z", True), ("z", True)]
    if pl.__version__ == "2.1.0":
        assert polars.select(theirs).rows() == [(True,)]
        with pytest.raises(pl.exceptions.InvalidOperationError):
            polars.with_columns(theirs)
    expect_sql(
        db,
        """select 'z' = first_value(k) over(partition by k order by i)
           from (values (0,'z'),(1,'z')) t(i,k) order by i""",
        [(True,), (True,)],
    )


DEVIATIONS: tuple[tuple[str, Callable[[duckdb.DuckDBPyConnection], None]], ...] = (
    ("deviation-01-null-join-keys", null_join_keys),
    ("deviation-02-null-grouping-keys", null_grouping_keys),
    ("deviation-03-int64-overflow", int64_overflow),
    ("deviation-04-empty-and-all-null-sums", empty_and_all_null_sums),
    ("deviation-05-grouping-order", grouping_order),
    ("deviation-06-right-full-joins", right_full_joins),
    ("deviation-07-nan-comparison", nan_comparison_and_keys),
    ("deviation-08-distinct-null", distinct_null),
    ("deviation-09-scalar-broadcast", scalar_broadcast),
    ("deviation-10-nested-group-context", nested_group_context),
    ("deviation-11-nan-extrema", nan_extrema),
    ("deviation-12-float-precision", float_precision),
    ("deviation-13-expression-names", expression_names),
    ("deviation-14-strict-casts", strict_casts),
    ("deviation-15-cast-matrix", cast_matrix),
    ("deviation-16-mixed-numeric-comparison", mixed_numeric_comparison),
    ("deviation-17-partitioned-windows", partitioned_windows),
    ("deviation-18-positional-access", positional_access),
    ("deviation-19-strict-fill-replacement", strict_fill_replacement),
    ("deviation-20-single-group-over-comparison", single_group_over_comparison),
)


@pytest.mark.parametrize("check", [pytest.param(check, id=name) for name, check in DEVIATIONS])
def test_oracle_deviation(
    check: Callable[[duckdb.DuckDBPyConnection], None], oracle_db: duckdb.DuckDBPyConnection
) -> None:
    check(oracle_db)


def test_deviation_registry_ids_match_design() -> None:
    design = (Path(__file__).resolve().parents[1] / "docs" / "design-doc.md").read_text(
        encoding="utf-8"
    )
    section = design.split("# 12. Реєстр відхилень від оракулів\n", 1)[1].split("# 13. Ризики", 1)[
        0
    ]
    documented = re.findall(r"^\| `(deviation-\d{2}-[a-z0-9-]+)` \|", section, flags=re.MULTILINE)
    assert documented == [name for name, _ in DEVIATIONS]
