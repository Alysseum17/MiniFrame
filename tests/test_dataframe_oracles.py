from collections.abc import Sequence
from operator import index
from typing import SupportsIndex

import pandas as pd
import polars as pl
import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from strategies import INT_SAMPLES, sized_lists

import miniframe as mf
from miniframe import Boolean, CellValue, DType, Int64, String, col
from miniframe.dtype import INT64_MAX, INT64_MIN
from miniframe.ops.join import JoinMode

PANDAS_TYPES = {Int64: "Int64", Boolean: "boolean", String: "string"}
POLARS_TYPES = {Int64: pl.Int64, Boolean: pl.Boolean, String: pl.String}


def pandas_frame(data: dict[str, list[CellValue]], schema: dict[str, DType]) -> pd.DataFrame:
    return pd.DataFrame(
        {name: pd.array(data[name], dtype=PANDAS_TYPES[dtype]) for name, dtype in schema.items()}
    )


def pandas_cell(value: object, dtype: DType) -> CellValue:
    if value is pd.NA:
        return None
    if dtype is Int64:
        assert isinstance(value, SupportsIndex)
        return index(value)
    if dtype is Boolean:
        return bool(value)
    assert isinstance(value, str)
    return value


def matches_pandas(actual: mf.DataFrame, expected: pd.DataFrame, schema: dict[str, DType]) -> None:
    assert actual.columns == list(expected.columns) == list(schema)
    assert actual.shape == expected.shape
    assert list(actual.schema.items()) == list(schema.items())
    for name, dtype in schema.items():
        dtype_name = PANDAS_TYPES[dtype]
        allowed = {dtype_name, "int64"} if dtype is Int64 else {dtype_name}
        assert str(expected[name].dtype) in allowed
    rows = [
        tuple(pandas_cell(cell, dtype) for cell, dtype in zip(row, schema.values(), strict=True))
        for row in expected.itertuples(index=False, name=None)
    ]
    assert actual.rows() == rows


def matches_polars(actual: mf.DataFrame, expected: pl.DataFrame) -> None:
    assert actual.columns == expected.columns
    assert actual.shape == expected.shape
    assert {name: POLARS_TYPES[dtype] for name, dtype in actual.schema.items()} == dict(
        expected.schema
    )
    assert actual.rows() == expected.rows()


type Record = tuple[int | None, int | None, bool | None, str | None]
SCHEMA = {"a": Int64, "b": Int64, "ok": Boolean, "label": String, "id": Int64}


def eager_data(rows: Sequence[Record]) -> dict[str, list[CellValue]]:
    return {
        "a": [row[0] for row in rows],
        "b": [row[1] for row in rows],
        "ok": [row[2] for row in rows],
        "label": [row[3] for row in rows],
        "id": list(range(len(rows))),
    }


@given(
    rows=sized_lists(
        st.tuples(
            st.none() | INT_SAMPLES,
            st.none() | st.integers(-2, 2),
            st.none() | st.booleans(),
            st.sampled_from([None, "", "a", "猫"]),
        ),
        20,
    ),
    descending=st.tuples(st.booleans(), st.booleans()),
    nulls_last=st.tuples(st.booleans(), st.booleans()),
)
@example(
    rows=[
        (2**53 + 1, None, True, "猫"),
        (2**53 + 1, 2, True, None),
        (2**53, 1, True, "a"),
        (2**53 + 1, 2, True, "later"),
        (None, 2, True, ""),
        (None, 1, False, ""),
        (2**53 + 1, None, None, "other"),
        (2**53 + 1, 1, True, "ok"),
    ],
    descending=(False, True),
    nulls_last=(True, False),
)
def test_nullable_eager_pipeline_against_pandas_and_polars(
    rows: list[Record], descending: tuple[bool, bool], nulls_last: tuple[bool, bool]
) -> None:
    data = eager_data(rows)
    frame = mf.DataFrame(data, schema=SCHEMA)
    pandas = pandas_frame(data, SCHEMA)
    polars = pl.DataFrame(
        data, schema={name: POLARS_TYPES[dtype] for name, dtype in SCHEMA.items()}
    )
    names = ["a", "b"]
    sorted_frame = frame.sort(names, descending=descending, nulls_last=nulls_last)
    sorted_pandas = pandas
    for name, direction, placement in reversed(
        list(zip(names, descending, nulls_last, strict=True))
    ):
        sorted_pandas = sorted_pandas.sort_values(
            name,
            kind="stable",
            ascending=not direction,
            na_position="last" if placement else "first",
        )
    sorted_polars = polars.sort(
        names, descending=list(descending), nulls_last=list(nulls_last), maintain_order=True
    )
    matches_pandas(sorted_frame, sorted_pandas, SCHEMA)
    matches_polars(sorted_frame, sorted_polars)

    predicate = col("ok") & ((col("a") >= 0) | col("b").is_null())
    pandas_predicate = pandas["ok"] & ((pandas["a"] >= 0) | pandas["b"].isna())
    polars_predicate = pl.col("ok") & ((pl.col("a") >= 0) | pl.col("b").is_null())
    matches_pandas(frame.filter(predicate), pandas.loc[pandas_predicate.fillna(False)], SCHEMA)
    matches_polars(frame.filter(predicate), polars.filter(polars_predicate))

    reduced = sorted_frame.drop_nulls(["label"]).unique(subset=names)
    matches_pandas(
        reduced,
        sorted_pandas.dropna(subset=["label"]).drop_duplicates(subset=names, keep="first"),
        SCHEMA,
    )
    matches_polars(
        reduced,
        sorted_polars.drop_nulls(["label"]).unique(subset=names, keep="first", maintain_order=True),
    )


@given(
    rows=sized_lists(
        st.tuples(
            st.sampled_from([None, 0, 1, 2**53, 2**53 + 1, INT64_MIN, INT64_MAX]),
            st.none() | st.integers(-30, 30),
        ),
        24,
    )
)
@example(rows=[(None, None), (2**53 + 1, -1), (2**53, 5), (2**53 + 1, 3), (0, None)])
def test_nullable_group_reductions_against_pandas_and_polars(
    rows: list[tuple[int | None, int | None]],
) -> None:
    data: dict[str, list[CellValue]] = {"k": [k for k, _ in rows], "v": [v for _, v in rows]}
    schema = {"k": Int64, "v": Int64}
    result_schema = {"k": Int64, "total": Int64, "valid": Int64, "low": Int64, "high": Int64}
    value, p = col("v"), pl.col("v")
    actual = (
        mf.DataFrame(data, schema=schema)
        .group_by("k")
        .agg(
            value.sum().alias("total"),
            value.count().alias("valid"),
            value.min().alias("low"),
            value.max().alias("high"),
        )
    )
    pandas = (
        pandas_frame(data, schema)
        .groupby("k", sort=False, dropna=False, as_index=False)
        .agg(total=("v", "sum"), valid=("v", "count"), low=("v", "min"), high=("v", "max"))
    )
    polars = (
        pl.DataFrame(data, schema={"k": pl.Int64, "v": pl.Int64})
        .group_by("k", maintain_order=True)
        .agg(
            p.sum().alias("total"),
            p.count().cast(pl.Int64).alias("valid"),
            p.min().alias("low"),
            p.max().alias("high"),
        )
    )
    matches_pandas(actual, pandas, result_schema)
    matches_polars(actual, polars)


@pytest.mark.parametrize("how", ["inner", "left"])
def test_ordered_nullable_payload_join_against_pandas(how: JoinMode) -> None:
    left: dict[str, list[CellValue]] = {
        "k": [2**53 + 1, 2**53, 2**53 + 1, INT64_MIN],
        "l": [INT64_MAX, None, INT64_MIN, 5],
    }
    right: dict[str, list[CellValue]] = {
        "k": [2**53 + 1, INT64_MAX, 2**53 + 1],
        "r": [INT64_MIN, 7, INT64_MAX],
    }
    left_schema, right_schema = {"k": Int64, "l": Int64}, {"k": Int64, "r": Int64}
    actual = mf.DataFrame(left, schema=left_schema).join(
        mf.DataFrame(right, schema=right_schema),
        on="k",
        how=how,
    )
    expected = pandas_frame(left, left_schema).merge(
        pandas_frame(right, right_schema),
        on="k",
        how=how,
        sort=False,
    )
    matches_pandas(actual, expected, left_schema | right_schema)
    assert actual.height == (4 if how == "inner" else 6)


@given(
    samples=sized_lists(st.none() | st.integers(-20, 20), 18),
    size=st.integers(1, 7),
    minimum=st.integers(1, 7),
)
@example(samples=[None, 2, 4, None, -1], size=2, minimum=1)
def test_nullable_ordinary_windows_against_polars(
    samples: list[int | None], size: int, minimum: int
) -> None:
    minimum = min(size, minimum)
    frame = mf.DataFrame({"a": samples}, schema={"a": Int64})
    oracle = pl.DataFrame({"a": samples}, schema={"a": pl.Int64})
    a, p = col("a"), pl.col("a")
    result = frame.select(
        a.cum_sum().alias("prefix"),
        a.rolling_sum(size, minimum).alias("total"),
        a.rolling_min(size, minimum).alias("low"),
    )
    expected = oracle.select(
        p.cum_sum().alias("prefix"),
        p.rolling_sum(size, min_samples=minimum).alias("total"),
        p.rolling_min(size, min_samples=minimum).alias("low"),
    )
    matches_polars(result, expected)
