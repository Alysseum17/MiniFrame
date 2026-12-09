from collections import deque
from collections.abc import Callable, Iterable, Iterator, Set
from math import copysign, isnan, nan
from typing import cast

import polars as pl
import pytest
from helpers import assert_fails, number
from hypothesis import given, settings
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
    Series,
    ShapeError,
    String,
    col,
    lit,
)
from miniframe.column import Column
from miniframe.dtype import INT64_MAX, INT64_MIN
from miniframe.eval import evaluate_expr


class SinglePass:
    def __init__(self) -> None:
        self.calls = 0

    def __iter__(self) -> Iterator[int | None]:
        self.calls += 1
        assert self.calls == 1
        yield from (None, 2)


def test_construction_copies_inputs_and_returns_fresh_metadata() -> None:
    source = SinglePass()
    labels = ["Ї", ""]
    df = DataFrame({"id": source, "label": labels}, schema={"label": Categorical})
    labels.clear()
    df.columns.reverse()
    df.schema.clear()
    df["id"].to_list().clear()
    assert df.shape == (2, 2)
    assert df.columns == ["id", "label"]
    assert df.schema == {"id": Int64, "label": Categorical}
    assert df.rows() == [(None, "Ї"), (2, "")]
    assert df.column("label").equals(Series("label", ["Ї", ""], Categorical))


@pytest.mark.parametrize("from_mapping", [False, True], ids=["schema-only", "empty-mapping"])
def test_empty_frame_keeps_the_declared_schema(from_mapping: bool) -> None:
    schema = {"text": String, "flag": Boolean, "cat": Categorical}
    empty = DataFrame({}, schema=schema) if from_mapping else DataFrame(schema=schema)
    assert empty.columns == list(schema)
    assert empty.schema == schema
    assert empty.shape == (0, 3)


def test_empty_column_name_with_an_explicit_dtype() -> None:
    assert DataFrame({"": [None]}, schema={"": Float64}).rows() == [(None,)]


def test_from_series_keeps_names_order_and_values() -> None:
    items = [Series("猫", ["b", None, "a"], Categorical), Series("f", [nan, -0.0, None])]
    frame = DataFrame.from_series(items)
    assert frame.columns == ["猫", "f"]
    assert all(frame[item.name].equals(item) for item in items)
    items.clear()
    assert frame.shape == (3, 2)


def test_from_series_without_series_is_the_empty_frame() -> None:
    assert DataFrame.from_series([]).equals(DataFrame())


@pytest.mark.parametrize(
    ("construct", "error", "message"),
    [
        pytest.param(
            lambda: DataFrame({"a": [1], "b": []}, schema={"b": String}),
            ShapeError,
            "columns must have equal lengths",
            id="unequal-column-lengths",
        ),
        pytest.param(
            lambda: DataFrame({"a": [None]}),
            SchemaError,
            "empty or all-null Series requires an explicit dtype",
            id="all-null-inference",
        ),
        pytest.param(
            lambda: DataFrame({"a": []}),
            SchemaError,
            "empty or all-null Series requires an explicit dtype",
            id="empty-inference",
        ),
        pytest.param(
            lambda: DataFrame({"a": [1, True]}),
            SchemaError,
            "Int64 cannot store bool at position 1",
            id="mixed-int-bool",
        ),
        pytest.param(
            lambda: DataFrame({"a": [1]}, schema={"a": Float64}),
            SchemaError,
            "Float64 cannot store int at position 0",
            id="explicit-float-with-int",
        ),
        pytest.param(
            lambda: DataFrame({1: [1]}),  # type: ignore[dict-item]
            SchemaError,
            "column name must be a string",
            id="nonstring-data-key",
        ),
        pytest.param(
            lambda: DataFrame({"a": [1]}, schema={"z": Int64}),
            SchemaError,
            "schema column missing from data: 'z'",
            id="schema-key-absent-from-data",
        ),
        pytest.param(
            lambda: DataFrame(schema={"a": None}),  # type: ignore[dict-item]
            SchemaError,
            "invalid dtype for 'a'",
            id="unsupported-schema-dtype",
        ),
        pytest.param(
            lambda: DataFrame(schema={1: Int64}),  # type: ignore[dict-item]
            SchemaError,
            "column name must be a string",
            id="nonstring-schema-key",
        ),
        pytest.param(
            lambda: DataFrame(schema=[]),  # type: ignore[arg-type]
            SchemaError,
            "schema must be a mapping",
            id="schema-is-list",
        ),
        pytest.param(
            lambda: DataFrame([1]),  # type: ignore[arg-type]
            TypeError,
            "data must be a mapping",
            id="data-is-list",
        ),
        pytest.param(
            lambda: DataFrame.from_series([1]),  # type: ignore[list-item]
            TypeError,
            "expected a Series",
            id="nonseries-input",
        ),
        pytest.param(
            lambda: DataFrame.from_series([Series("x", [1])] * 2),
            SchemaError,
            "duplicate column name: 'x'",
            id="duplicate-series-name",
        ),
        pytest.param(
            lambda: DataFrame.from_series([Series("x", [1]), Series("y", [1, 2])]),
            ShapeError,
            "columns must have equal lengths",
            id="unequal-series-lengths",
        ),
    ],
)
def test_invalid_construction(
    construct: Callable[[], DataFrame], error: type[Exception], message: str
) -> None:
    assert_fails(construct, error, message)


def sample_projection_frame() -> DataFrame:
    return DataFrame({"a": [1, None, 3], "b": [2, 3, 4]})


def test_select_computes_expressions_and_broadcasts_scalars() -> None:
    df = sample_projection_frame()
    before = frame_snapshot(df)
    selected = df.select(
        "b", col("a") * col("b"), col("a").mean().alias("avg"), lit(None).cast(String).alias("null")
    )
    assert selected.columns == ["b", "a", "avg", "null"]
    assert selected.schema == {"b": Int64, "a": Int64, "avg": Float64, "null": String}
    assert selected.rows() == [(2, 2, 2.0, None), (3, None, 2.0, None), (4, 12, 2.0, None)]
    assert frame_snapshot(df) == before


def test_with_columns_reads_original_column_even_when_replaced() -> None:
    df = sample_projection_frame()
    before = frame_snapshot(df)
    result = df.with_columns(
        lit(False).alias("new"), (col("a") + 1).alias("a"), (col("a") * 2).alias("twice")
    )
    assert result.columns == ["a", "b", "new", "twice"]
    assert result.rows() == [(2, 2, False, 2), (None, 3, False, None), (4, 4, False, 6)]
    assert df.rows() == [(1, 2), (None, 3), (3, 4)]
    assert frame_snapshot(df) == before


def test_empty_with_columns_returns_equal_distinct_frame() -> None:
    df = sample_projection_frame()
    result = df.with_columns()
    assert result is not df
    assert result.equals(df)


def test_aggregate_projection_on_empty_frame_keeps_output_dtype() -> None:
    result = sample_projection_frame().head(0).select(col("b").mean())
    assert result.schema == {"b": Float64}
    assert result.shape == (0, 1)


@pytest.mark.parametrize(
    ("operation", "error", "message"),
    [
        pytest.param(
            lambda d: d["z"], ColumnNotFoundError, "column not found: 'z'", id="lookup-missing"
        ),
        pytest.param(
            lambda d: d.select("z"),
            ColumnNotFoundError,
            "column not found: 'z'",
            id="select-missing",
        ),
        pytest.param(
            lambda d: d.select("a", col("a").mean()),
            SchemaError,
            "duplicate output name: 'a'",
            id="select-duplicate-output",
        ),
        pytest.param(
            lambda d: d.with_columns("a", lit(3).alias("a")),
            SchemaError,
            "duplicate output name: 'a'",
            id="with-columns-duplicate-output",
        ),
        pytest.param(
            lambda d: d.with_columns(lit(1).alias("x"), col("x").alias("y")),
            ColumnNotFoundError,
            "column not found: 'x'",
            id="with-columns-new-name-reference",
        ),
        pytest.param(
            lambda d: d.select(lit(None)),
            SchemaError,
            "an untyped null needs a dtype to broadcast",
            id="select-untyped-null",
        ),
        pytest.param(
            lambda d: d.select(1),
            TypeError,
            "expected an expression built with col() or lit()",
            id="select-non-expression",
        ),
        pytest.param(
            lambda d: d.drop("z"), ColumnNotFoundError, "column not found: 'z'", id="drop-missing"
        ),
        pytest.param(
            lambda d: d.drop(2), SchemaError, "column name must be a string", id="drop-nonstring"
        ),
        pytest.param(
            lambda d: d.drop("a", "a"), SchemaError, "duplicate drop name: 'a'", id="drop-duplicate"
        ),
        pytest.param(
            lambda d: d.rename({"z": "k"}),
            ColumnNotFoundError,
            "column not found: 'z'",
            id="rename-missing",
        ),
        pytest.param(
            lambda d: d.rename({"a": 1}),
            SchemaError,
            "column name must be a string",
            id="rename-nonstring-target",
        ),
        pytest.param(
            lambda d: d.rename({"a": "b"}),
            SchemaError,
            "renaming produces duplicate column names",
            id="rename-duplicate-result",
        ),
        pytest.param(
            lambda d: d.rename([]), TypeError, "rename requires a mapping", id="rename-nonmapping"
        ),
        pytest.param(
            lambda d: d.equals(None), TypeError, "other must be a DataFrame", id="equals-nonframe"
        ),
        pytest.param(
            lambda d: d.equals(d, null_equal=1),
            TypeError,
            "null_equal must be a bool",
            id="equals-nonboolean-flag",
        ),
    ],
)
def test_invalid_operations(
    operation: Callable[[DataFrame], object], error: type[Exception], message: str
) -> None:
    frame = DataFrame({"a": [1], "b": [2]})
    assert_fails(lambda: operation(frame), error, message, frame)


@pytest.mark.parametrize("name", ["a", "new"], ids=["existing", "new"])
def test_assignment_is_rejected(name: str) -> None:
    frame = sample_projection_frame()

    def assign() -> None:
        frame[name] = Series(name, [10, 20, 30])  # type: ignore[index]

    assert_fails(assign, TypeError, "'DataFrame' object does not support item assignment", frame)


@pytest.mark.parametrize(
    ("predicate", "error", "message"),
    [
        pytest.param(
            col("missing").is_null(),
            ColumnNotFoundError,
            "column not found: 'missing'",
            id="missing-column",
        ),
        pytest.param(
            "a", TypeError, "expected an expression built with col() or lit()", id="string"
        ),
        pytest.param(col("a"), SchemaError, "filter predicate must be Boolean", id="int-column"),
        pytest.param(
            lit("text"), SchemaError, "filter predicate must be Boolean", id="string-literal"
        ),
    ],
)
def test_filter_rejects_invalid_predicate(
    predicate: object, error: type[Exception], message: str
) -> None:
    frame = sample_projection_frame()
    assert_fails(lambda: frame.filter(cast(Expr, predicate)), error, message, frame)


def test_filter_checks_overflow_in_boolean_expression() -> None:
    frame = DataFrame({"a": [INT64_MAX, None]})
    assert_fails(lambda: frame.filter(col("a") + 1 > 0), ComputeError, "Int64 overflow", frame)


@pytest.mark.parametrize(
    ("by", "options", "error", "message"),
    [
        pytest.param(
            "missing", {}, ColumnNotFoundError, "column not found: 'missing'", id="missing-name"
        ),
        pytest.param(
            col("missing") + 1,
            {},
            ColumnNotFoundError,
            "column not found: 'missing'",
            id="missing-expression-dependency",
        ),
        pytest.param({"a", "b"}, {}, TypeError, "expected a sequence", id="unordered-key-set"),
        pytest.param([], {}, ValueError, "at least one sort key is required", id="empty-keys"),
        pytest.param(
            ["a", "b"],
            {"descending": [False]},
            ShapeError,
            "descending requires one flag per sort key",
            id="flag-count",
        ),
        pytest.param(
            "a",
            {"nulls_last": [1]},
            TypeError,
            "nulls_last flags must be bools",
            id="nonboolean-flag",
        ),
        pytest.param(
            ["a", "b"],
            {"descending": {True, False}},
            TypeError,
            "descending must be a bool or a sequence of bools",
            id="unordered-descending-set",
        ),
        pytest.param(
            ["a", "b"],
            {"nulls_last": frozenset({True, False})},
            TypeError,
            "nulls_last must be a bool or a sequence of bools",
            id="unordered-nulls-last-set",
        ),
    ],
)
def test_sort_rejects_invalid_keys_or_flags(
    by: object, options: dict, error: type[Exception], message: str
) -> None:
    frame = sample_projection_frame()
    assert_fails(lambda: frame.sort(by, **options), error, message, frame)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("subset", "error", "message"),
    [
        pytest.param(
            ["missing"], ColumnNotFoundError, "column not found: 'missing'", id="missing-subset"
        ),
        pytest.param("ab", TypeError, "expected a sequence", id="string-subset"),
    ],
)
def test_unique_rejects_invalid_subset(
    subset: object, error: type[Exception], message: str
) -> None:
    frame = sample_projection_frame()
    assert_fails(lambda: frame.unique(subset), error, message, frame)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("subset", "error", "message"),
    [
        pytest.param(
            ["missing"], ColumnNotFoundError, "column not found: 'missing'", id="missing-subset"
        ),
        pytest.param("a", TypeError, "expected a sequence", id="string-subset"),
        pytest.param({"a", "b"}, TypeError, "expected a sequence", id="unordered-subset"),
    ],
)
def test_drop_nulls_rejects_invalid_subset(
    subset: object, error: type[Exception], message: str
) -> None:
    frame = sample_projection_frame()
    assert_fails(lambda: frame.drop_nulls(subset), error, message, frame)  # type: ignore[arg-type]


def test_result_height_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("miniframe.frame.evaluate_expr", lambda *args, **kwargs: Column([], Int64))
    frame = DataFrame({"a": [1]})
    assert_fails(
        lambda: frame.select("a"),
        ShapeError,
        "expression result height differs from frame height",
        frame,
    )


def test_rename_allows_swapping_column_names() -> None:
    df = DataFrame({"a": range(7), "b": range(10, 17)})
    swapped = df.rename({"a": "b", "b": "a"})
    assert swapped.columns == ["b", "a"]
    assert swapped.rows() == df.rows()


def test_drop_removes_named_column() -> None:
    df = DataFrame({"a": range(7), "b": range(10, 17)})
    assert df.drop("a").equals(df.select("b"))


@pytest.mark.parametrize(("method", "rows"), [("head", slice(0, 5)), ("tail", slice(-5, None))])
def test_head_and_tail_return_bounded_rows(method: str, rows: slice) -> None:
    df = DataFrame({"a": range(7), "b": range(10, 17)})
    select_end = getattr(df, method)
    assert select_end().rows() == df.rows()[rows]
    assert select_end(0).schema == df.schema
    assert select_end(9).equals(df)


@pytest.mark.parametrize("method", ["head", "tail"])
@pytest.mark.parametrize(
    ("n", "error", "message"),
    [
        pytest.param(True, TypeError, "n must be an int", id="boolean-length"),
        pytest.param(-1, ValueError, "n must be nonnegative", id="negative-length"),
    ],
)
def test_head_and_tail_reject_invalid_lengths(
    method: str, n: int, error: type[Exception], message: str
) -> None:
    frame = sample_projection_frame()
    assert_fails(lambda: getattr(frame, method)(n), error, message, frame)


def test_zero_columns() -> None:
    df = DataFrame({"id": range(5)})
    for bare in (df.select(), df.drop("id")):
        assert bare.shape == (5, 0)
        assert bare.rows() == [()] * 5
        records = bare.to_dicts()
        records[0]["a"] = 1
        assert records == [{"a": 1}, {}, {}, {}, {}]
        assert bare.to_dicts() == [{} for _ in range(5)]
        assert bare.filter(lit(True)).equals(bare)
        assert bare.filter(lit(False)).equals(DataFrame())
        assert bare.filter(lit(None).cast(Boolean)).equals(DataFrame())
        assert bare.unique().shape == (1, 0)
        assert bare.drop_nulls().equals(bare)
        assert bare.head(2).vstack(bare.tail(3)).equals(bare)
        assert not bare.equals(DataFrame())
        assert bare.select(lit(2)).rows() == [(2,)] * 5
    assert DataFrame().unique().shape == (0, 0)
    assert df.filter(lit(False)).schema == df.schema


def float_and_categorical_keys() -> DataFrame:
    return DataFrame(
        {"f": [nan, None, -0.0, nan, 0.0, None, nan], "c": list("bbabbba"), "id": range(7)},
        schema={"c": Categorical},
    )


def test_unique_treats_nans_and_zero_signs_as_one_key() -> None:
    df = float_and_categorical_keys()
    assert df.unique(["c", "f"])["id"].to_list() == [0, 1, 2, 4, 6]
    assert df.unique([])["id"].to_list() == [0]


def test_drop_nulls_keeps_nan_rows() -> None:
    df = float_and_categorical_keys()
    assert df.drop_nulls(["f"])["id"].to_list() == [0, 2, 3, 4, 6]
    assert df.drop_nulls([]).equals(df)


def test_sort_orders_float_and_categorical_keys() -> None:
    df = float_and_categorical_keys()
    assert df.sort(["f", "c"], descending=[True, False], nulls_last=[True, False])[
        "id"
    ].to_list() == [6, 0, 3, 2, 4, 1, 5]
    assert df.sort(-col("id"))["id"].to_list() == list(reversed(range(7)))


def test_series_unique_keeps_the_first_zero_sign() -> None:
    unique = float_and_categorical_keys()["f"].unique()
    assert unique.equals(Series("f", [nan, None, 0.0]))
    assert copysign(1, number(unique[2])) == -1


def test_frames_with_nulls_differ_from_themselves_without_null_equality() -> None:
    df = float_and_categorical_keys()
    assert not df.equals(df, null_equal=False)


def test_vstack_preserves_order_values_and_schema() -> None:
    schema = {"c": Categorical, "s": String, "f": Float64, "b": Boolean, "i": Int64}
    left = DataFrame(
        {"c": ["b", "猫"], "s": [None, ""], "f": [nan, -0.0], "b": [True, None], "i": [0, None]},
        schema=schema,
    )
    right = DataFrame(
        {
            "c": ["猫", "b", None],
            "s": ["猫", "", None],
            "f": [0.0, None, 3.0],
            "b": [None, False, True],
            "i": [1, 2, -3],
        },
        schema=schema,
    )
    both = left.vstack(right)
    assert both.head(2).equals(left)
    assert both.tail(3).equals(right)
    assert both.schema == schema
    assert copysign(1, number(both["f"][1])) == -1
    assert both.vstack(right).tail(6).equals(right.vstack(right))
    assert both.head(0).vstack(left).vstack(right.head(0)).equals(left)
    assert list(both.to_dicts()[0]) == list(schema)
    assert both.to_dicts()[2] == {"c": "猫", "s": "猫", "f": 0.0, "b": None, "i": 1}


@pytest.mark.parametrize(
    "other",
    [
        pytest.param(lambda d: d.select(*reversed(d.columns)), id="different-column-order"),
        pytest.param(lambda d: d.drop("a"), id="missing-column"),
        pytest.param(lambda d: d.with_columns(col("a").cast(Float64)), id="different-dtype"),
        pytest.param(lambda d: d.rename({"a": "other"}), id="different-name"),
    ],
)
def test_vstack_requires_identical_ordered_schema(other: Callable[[DataFrame], DataFrame]) -> None:
    left = sample_projection_frame()
    right = other(left)
    assert_fails(
        lambda: left.vstack(right),
        SchemaError,
        "vstack requires matching ordered schemas",
        left,
        right,
    )
    assert not left.equals(right)


def test_vstack_requires_frame_operand() -> None:
    frame = sample_projection_frame()
    assert_fails(
        lambda: frame.vstack(cast(DataFrame, None)), TypeError, "other must be a DataFrame", frame
    )


def test_frame_equality_normalizes_nan_and_signed_zero() -> None:
    assert DataFrame({"f": [-0.0, nan]}).equals(DataFrame({"f": [0.0, float("nan")]}))


@pytest.mark.parametrize(
    ("data", "with_nulls", "without_nulls"),
    [
        pytest.param({"a": [1, 2], "s": ["x", ""]}, True, True, id="valid-only"),
        pytest.param({"a": [None, None]}, True, False, id="null-only"),
        pytest.param({"a": [1, 2], "b": [None, None]}, True, False, id="one-null-column"),
        pytest.param({"a": []}, True, True, id="typed-empty"),
    ],
)
def test_frame_equality_delegates_the_null_flag(
    data: dict[str, list[CellValue]], with_nulls: bool, without_nulls: bool
) -> None:
    schema = {name: String if name == "s" else Int64 for name in data}
    left, right = DataFrame(data, schema=schema), DataFrame(data, schema=schema)
    for flag, expected in ((True, with_nulls), (False, without_nulls)):
        assert left.equals(right, null_equal=flag) is expected
        assert right.equals(left, null_equal=flag) is expected


def canonical(value: object) -> object:
    return "NaN" if isinstance(value, float) and isnan(value) else value


@settings(deadline=None)
@given(
    st.lists(
        st.tuples(
            st.one_of(st.none(), st.sampled_from([nan, -0.0, 0.0, 1.0, -2.0])),
            st.one_of(st.none(), st.sampled_from(["", "猫", "a"])),
            st.one_of(st.none(), st.booleans()),
        ),
        max_size=45,
    ),
    st.integers(0, 50),
)
def test_row_operations_against_python(
    records: list[tuple[float | None, str | None, bool | None]], n: int
) -> None:
    rows = [(*row, i) for i, row in enumerate(records)]
    names = ["f", "c", "keep", "id"]
    df = DataFrame(
        {name: [row[j] for row in rows] for j, name in enumerate(names)},
        schema=dict(zip(names, (Float64, Categorical, Boolean, Int64), strict=True)),
    )
    seen = []
    unique = []
    for row in rows:
        key = (canonical(row[0]), row[1])
        if key not in seen:
            seen.append(key)
            unique.append(row)
    ordered = sorted(rows, key=lambda r: (r[1] is not None, r[1]))
    ordered = sorted(
        ordered,
        key=lambda r: (
            r[0] is not None,
            r[0] is not None and isnan(r[0]),
            0 if r[0] is None or isnan(r[0]) else r[0],
        ),
        reverse=True,
    )
    for frame, expected in (
        (df.filter(col("keep")), [r for r in rows if r[2] is True]),
        (df.sort(["f", "c"], descending=[True, False], nulls_last=[True, False]), ordered),
        (df.unique(["f", "c"]), unique),
        (df.drop_nulls(), [r for r in rows if None not in r]),
        (df.drop_nulls(["c"]), [r for r in rows if r[1] is not None]),
        (df.head(n), rows[:n]),
        (df.tail(n), rows[len(rows) - min(n, len(rows)) :]),
        (df.vstack(df), rows + rows),
        (df, rows),
    ):
        assert frame.columns == names
        assert frame.schema == df.schema
        assert frame.shape == (len(expected), len(names))
        assert [tuple(map(canonical, row)) for row in frame.rows()] == [
            tuple(map(canonical, row)) for row in expected
        ]
        for name in names:
            assert len(frame[name]) == frame.height
    expr = col("id") * 2 + 1
    reference = evaluate_expr(expr, {"id": Column(range(len(rows)), Int64)}, height=len(rows))
    assert isinstance(reference, Column)
    assert df.select(expr)["id"].to_list() == reference.to_list()
    copy = df.head(n).vstack(df.tail(max(0, len(rows) - n)))
    assert df.equals(copy) and copy.equals(df)


def test_polars_eager_pipeline() -> None:
    data: dict[str, list[CellValue]] = {
        "k": [2, None, 1, 2, 2],
        "v": [5, 9, 4, 6, 7],
        "flag": [True, True, None, False, True],
    }
    df = DataFrame(data)
    ref = pl.DataFrame(data)
    result = df.with_columns((col("v") * 2).alias("v")).filter(col("flag")).sort("k").unique(["k"])
    expected = (
        ref.with_columns((pl.col("v") * 2).alias("v"))
        .filter(pl.col("flag"))
        .sort("k", maintain_order=True)
        .unique(subset=["k"], keep="first", maintain_order=True)
    )
    assert result.rows() == expected.rows()


def test_unique_all_columns_and_boolean_filter() -> None:
    df = DataFrame(
        {"age": [18, 18, 22, None, 16, 22], "active": [True, True, None, True, True, False]}
    )
    assert df.unique().rows() == [(18, True), (22, None), (None, True), (16, True), (22, False)]
    assert df.filter((col("age") >= 18) & col("active")).rows() == [(18, True), (18, True)]
    assert df.filter(lit(False)).columns == ["age", "active"]


type Build = Callable[[object, DType | None], Series]


def build_series(values: Iterable[object], dtype: DType | None = None) -> Series:
    return Series("a", values, dtype)


def build_frame_column(values: Iterable[object], dtype: DType | None = None) -> Series:
    return DataFrame({"a": values}, schema=None if dtype is None else {"a": dtype})["a"]


CONSTRUCTORS = pytest.mark.parametrize(
    "build",
    [
        pytest.param(build_frame_column, id="DataFrame"),
        pytest.param(build_series, id="Series"),
    ],
)


@pytest.mark.parametrize(
    "values",
    [
        pytest.param({"x", "y", "z"}, id="set"),
        pytest.param("abc", id="str"),
        pytest.param(b"ab", id="bytes"),
    ],
)
@pytest.mark.parametrize(
    "construct",
    [
        pytest.param(lambda values: DataFrame({"a": values}), id="DataFrame"),
        pytest.param(lambda values: Series("a", values), id="Series"),
    ],
)
def test_h5_constructors_reject_unordered_or_text_values(
    construct: Callable[[object], object], values: object
) -> None:
    with pytest.raises(TypeError, match="^expected a sequence$"):
        construct(values)


class TextSubclass(str):
    pass


class CustomSet(Set[int]):
    def __contains__(self, item: object) -> bool:
        return item in {1, 2}

    def __iter__(self) -> Iterator[int]:
        return iter((2, 1))

    def __len__(self) -> int:
        return 2


@CONSTRUCTORS
@pytest.mark.parametrize(
    ("values", "dtype"),
    [
        pytest.param({1, 2}, Int64, id="set"),
        pytest.param(CustomSet(), Int64, id="custom-set"),
        pytest.param(set(), Int64, id="empty-set"),
        pytest.param(frozenset({1, 2}), Int64, id="frozenset"),
        pytest.param(frozenset(), Int64, id="empty-frozenset"),
        pytest.param("abc", String, id="str"),
        pytest.param("abc", Categorical, id="str-as-categories"),
        pytest.param("", String, id="empty-str"),
        pytest.param(TextSubclass("abc"), String, id="str-subclass"),
        pytest.param(b"ab", Int64, id="bytes"),
        pytest.param(b"", Int64, id="empty-bytes"),
        pytest.param(bytearray(b"ab"), Int64, id="bytearray"),
        pytest.param(bytearray(), Int64, id="empty-bytearray"),
        pytest.param(5, Int64, id="int"),
        pytest.param(1.5, Float64, id="float"),
        pytest.param(True, Boolean, id="bool"),
        pytest.param(None, Int64, id="none"),
        pytest.param(object(), Int64, id="object"),
    ],
)
@pytest.mark.parametrize("explicit", [False, True], ids=["inferred", "explicit"])
def test_constructors_reject_scalar_and_unordered_values(
    build: Build, values: object, dtype: DType, explicit: bool
) -> None:
    with pytest.raises(TypeError, match="^expected a sequence$"):
        build(values, dtype if explicit else None)


def test_frame_rejects_an_invalid_column_after_a_valid_one() -> None:
    valid = [1, 2]
    with pytest.raises(TypeError, match="^expected a sequence$"):
        DataFrame({"a": valid, "b": {1, 2}})
    assert valid == [1, 2]


class IndexedOnly:
    def __getitem__(self, index: int) -> int | None:
        return (3, None, 1)[index]


@CONSTRUCTORS
@pytest.mark.parametrize(
    "make",
    [
        pytest.param(list, id="list"),
        pytest.param(tuple, id="tuple"),
        pytest.param(deque, id="deque"),
        pytest.param(iter, id="iterator"),
        pytest.param(lambda values: (value for value in values), id="generator"),
        pytest.param(lambda values: map(lambda value: value, values), id="map"),
        pytest.param(lambda values: dict(enumerate(values)).values(), id="dict-values"),
        pytest.param(lambda values: IndexedOnly(), id="indexed-only"),
    ],
)
@pytest.mark.parametrize("dtype", [None, Int64], ids=["inferred", "explicit"])
def test_constructors_keep_the_order_of_accepted_inputs(
    build: Build, make: Callable[[list[int | None]], Iterable[object]], dtype: DType | None
) -> None:
    result = build(make([3, None, 1]), dtype)
    assert result.dtype is Int64
    assert result.null_count == 1
    assert result.to_list() == [3, None, 1]


@CONSTRUCTORS
@pytest.mark.parametrize("dtype", [None, Int64], ids=["inferred", "explicit"])
def test_constructors_consume_one_shot_iterators_once(build: Build, dtype: DType | None) -> None:
    produced = []

    def values() -> Iterator[int | None]:
        for value in (None, 2, None, 1):
            produced.append(value)
            yield value

    source = values()
    assert build(source, dtype).to_list() == [None, 2, None, 1]
    assert produced == [None, 2, None, 1]
    assert next(source, "exhausted") == "exhausted"


@CONSTRUCTORS
def test_constructors_iterate_a_single_pass_iterable_once(build: Build) -> None:
    source = SinglePass()
    assert build(source, Int64).to_list() == [None, 2]
    assert source.calls == 1


@CONSTRUCTORS
def test_constructors_propagate_errors_from_generators(build: Build) -> None:
    def values() -> Iterator[int]:
        yield 1
        raise TypeError("broken source")

    with pytest.raises(TypeError, match="^broken source$"):
        build(values(), Int64)


@CONSTRUCTORS
@pytest.mark.parametrize("make", [list, tuple, iter], ids=["list", "tuple", "iterator"])
@pytest.mark.parametrize("dtype", [Int64, Float64, Boolean, String, Categorical], ids=str)
def test_constructors_accept_empty_inputs_with_a_dtype(
    build: Build, make: Callable[[list[object]], Iterable[object]], dtype: DType
) -> None:
    result = build(make([]), dtype)
    assert result.dtype is dtype
    assert result.to_list() == []


@CONSTRUCTORS
@pytest.mark.parametrize("values", [["abc"], ["abc", None, ""], ["Київ", "b"]])
@pytest.mark.parametrize("dtype", [None, String, Categorical], ids=["inferred", "string", "cat"])
def test_constructors_accept_text_cells(
    build: Build, values: list[str | None], dtype: DType | None
) -> None:
    original = values.copy()
    result = build(values, dtype)
    assert result.dtype is (String if dtype is None else dtype)
    assert result.to_list() == original
    assert values == original


@CONSTRUCTORS
@pytest.mark.parametrize(
    ("cell", "type_name"),
    [
        pytest.param({1}, "set", id="set"),
        pytest.param(b"ab", "bytes", id="bytes"),
        pytest.param([1], "list", id="list"),
        pytest.param(1j, "complex", id="complex"),
    ],
)
def test_constructors_reject_unsupported_cell_types(
    build: Build, cell: object, type_name: str
) -> None:
    with pytest.raises(SchemaError, match=f"^cannot infer dtype from {type_name}$"):
        build([None, cell], None)
    with pytest.raises(SchemaError, match=f"^Int64 cannot store {type_name} at position 1$"):
        build([1, cell], None)
    with pytest.raises(SchemaError, match=f"^String cannot store {type_name} at position 1$"):
        build([None, cell], String)


@pytest.mark.parametrize("overflow", [INT64_MIN - 1, INT64_MAX + 1], ids=["below", "above"])
@pytest.mark.parametrize("schema", [None, {"a": Int64}], ids=["inferred", "explicit"])
def test_frame_rejects_int64_overflow(overflow: int, schema: dict[str, DType] | None) -> None:
    values = [None, INT64_MIN, INT64_MAX, overflow]
    original = values.copy()
    with pytest.raises(ComputeError, match="^Int64 overflow at position 3$"):
        DataFrame({"a": values}, schema=schema)
    assert values == original
    assert DataFrame({"a": values[:3]}, schema=schema)["a"].to_list() == original[:3]


@CONSTRUCTORS
def test_constructors_accept_mapping_keys_and_memoryview(build: Build) -> None:
    assert build({3: "ignored", 1: "also ignored"}, None).to_list() == [3, 1]
    assert build(memoryview(b"\x03\x01"), None).to_list() == [3, 1]


def test_non_reflexive_frame_equality_when_nulls_do_not_match() -> None:
    frame = DataFrame({"x": [1, None]})
    assert frame.equals(frame)
    assert frame.equals(frame, null_equal=False) is False


@pytest.mark.parametrize(
    ("frame", "expected"),
    [
        (DataFrame(), "DataFrame(shape=(0, 0), schema={})"),
        (
            DataFrame(schema={"a": Int64, "b": String}),
            "DataFrame(shape=(0, 2), schema={'a': Int64, 'b': String})",
        ),
        (
            DataFrame({"a": [1, 2, 3]}).select(),
            "DataFrame(shape=(3, 0), schema={})\n  ()\n  ()\n  ()",
        ),
        (
            DataFrame(
                {"f": [-0.0, nan, None], "s": ["x", None, "'"], "b": [True, None, False]},
                schema={"s": Categorical},
            ),
            "DataFrame(shape=(3, 3), schema={'f': Float64, 's': Categorical, 'b': Boolean})\n"
            "  (-0.0, 'x', True)\n"
            "  (nan, None, None)\n"
            '  (None, "\'", False)',
        ),
        (
            DataFrame({"k": range(13)}),
            "DataFrame(shape=(13, 1), schema={'k': Int64})\n"
            + "".join(f"  ({i},)\n" for i in range(10))
            + "  ... 3 more rows",
        ),
    ],
)
def test_repr_shows_shape_schema_and_bounded_rows(frame: DataFrame, expected: str) -> None:
    assert repr(frame) == expected


def test_repr_reads_only_preview_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    frame = DataFrame({"a": range(5_000), "b": [None] * 5_000}, schema={"b": String})
    read: list[int] = []
    get = Column.get

    def counted(column: Column, index: int) -> CellValue:
        read.append(index)
        return get(column, index)

    monkeypatch.setattr(Column, "get", counted)
    assert repr(frame).endswith("  (9, None)\n  ... 4990 more rows")
    assert sorted(read) == sorted(list(range(10)) * 2)
