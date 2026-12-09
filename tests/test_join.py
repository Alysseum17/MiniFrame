from collections import Counter
from collections.abc import Callable
from functools import partial
from math import copysign, inf, isnan, nan
from typing import Any, cast

import duckdb
import polars as pl
import pytest
from helpers import assert_fails, assert_frame_consistent, integer, number
from hypothesis import example, given, settings
from hypothesis import strategies as st
from strategies import FLOAT_EDGES, INT_SAMPLES, logical_value, sized_lists

from miniframe import (
    Boolean,
    Categorical,
    CellValue,
    ColumnNotFoundError,
    DataFrame,
    DType,
    Float64,
    Int64,
    SchemaError,
    String,
)
from miniframe.column import Column
from miniframe.dtype import INT64_MAX, INT64_MIN
from miniframe.ops.join import JoinMode, hash_join_pairs, sort_merge_join_pairs

type Value = int | float | str | bool | None
type Row = tuple[Value, ...]
type Pair = tuple[int | None, int | None]
MODES: tuple[JoinMode, ...] = ("inner", "left", "right", "full")


def nested_pairs(left: list[Row], right: list[Row], how: JoinMode) -> list[Pair]:
    def equal(x: Value, y: Value) -> bool:
        if x is None or y is None:
            return False
        return x == y or (isinstance(x, float) and isinstance(y, float) and isnan(x) and isnan(y))

    pairs: list[Pair] = []
    for i, a in enumerate(left):
        matches = [
            (i, j)
            for j, b in enumerate(right)
            if all(equal(x, y) for x, y in zip(a, b, strict=True))
        ]
        if matches:
            pairs.extend(matches)
        elif how in ("left", "full"):
            pairs.append((i, None))
    if how in ("right", "full"):
        used = {j for _, j in pairs}
        pairs.extend((None, j) for j in range(len(right)) if j not in used)
    return pairs


def canonical(row: Row) -> tuple[object, ...]:
    return tuple(("nan",) if isinstance(x, float) and isnan(x) else x for x in row)


@pytest.mark.parametrize(
    ("how", "expected"),
    [
        ("inner", [(0, 0), (0, 1), (1, 0), (1, 1)]),
        ("left", [(0, 0), (0, 1), (1, 0), (1, 1), (2, None), (3, None)]),
        ("right", [(0, 0), (0, 1), (1, 0), (1, 1), (None, 2), (None, 3)]),
        ("full", [(0, 0), (0, 1), (1, 0), (1, 1), (2, None), (3, None), (None, 2), (None, 3)]),
    ],
)
def test_exact_order_and_schema(how: JoinMode, expected: list[Pair]) -> None:
    left_values, right_values = [1, 1, None, 2], [1, 1, None, 3]
    left = DataFrame({"p": range(4), "key": left_values})
    right = DataFrame({"id": right_values, "p": range(4)})
    left_keys = [Column.from_list(left_values, Int64)]
    right_keys = [Column.from_list(right_values, Int64)]
    for algorithm in (hash_join_pairs, sort_merge_join_pairs):
        assert algorithm(left_keys, right_keys, how=how) == expected
    result = left.join(right, left_on="key", right_on="id", how=how, suffix="_R")
    assert list(result.schema.items()) == [("p", Int64), ("key", Int64), ("p_R", Int64)]
    assert result.rows() == [
        (i, left["key"][i] if i is not None else right["id"][integer(j)], j) for i, j in expected
    ]
    assert_frame_consistent(result)
    assert left.rows() == [(0, 1), (1, 1), (2, None), (3, 2)]
    assert right.rows() == [(1, 0), (1, 1), (None, 2), (3, 3)]


def test_categorical_dictionaries_and_differently_ordered_keys() -> None:
    left = DataFrame(
        {
            "a": ["猫", "A", None, "A"],
            "p": [True, None, False, True],
            "b": [True, False, True, None],
        },
        schema={"a": Categorical},
    )
    right = DataFrame(
        {"y": [False, True, None, None], "x": ["A", "猫", "A", "Z"], "p": ["", "Ї", None, "末"]},
        schema={"x": Categorical, "p": Categorical},
    )
    result = left.join(right, left_on=["b", "a"], right_on=["y", "x"], how="full")
    assert list(result.schema.items()) == [
        ("a", Categorical),
        ("p", Boolean),
        ("b", Boolean),
        ("p_right", Categorical),
    ]
    assert result.rows() == [
        ("猫", True, True, "Ї"),
        ("A", None, False, ""),
        (None, False, True, None),
        ("A", True, None, None),
        ("A", None, None, None),
        ("Z", None, None, "末"),
    ]
    assert_frame_consistent(result)


@pytest.mark.parametrize("how", MODES)
@pytest.mark.parametrize(
    ("a", "b"),
    [
        ([], []),
        ([], [1, 2]),
        ([1, 2], []),
        ([None, None], [None, None]),
        ([1], [1]),
        ([1], [2]),
        ([3] * 3, [3] * 4),
    ],
)
def test_key_only_and_empty(a: list[int | None], b: list[int | None], how: JoinMode) -> None:
    left = DataFrame({"k": a}, schema={"k": Int64})
    right = DataFrame({"k": b}, schema={"k": Int64})
    expected = nested_pairs([(v,) for v in a], [(v,) for v in b], how)
    left_keys = [Column.from_list(a, Int64)]
    right_keys = [Column.from_list(b, Int64)]
    for algorithm in (hash_join_pairs, sort_merge_join_pairs):
        assert algorithm(left_keys, right_keys, how=how) == expected
    result = left.join(right, on="k", how=how)
    assert result.schema == {"k": Int64}
    assert result.rows() == [(a[i] if i is not None else b[integer(j)],) for i, j in expected]
    assert_frame_consistent(result)


def test_nan_cartesian_product_and_signed_zero_coalescing() -> None:
    left = DataFrame({"f": [nan, -0.0, float("nan"), nan], "s": ["s"] * 4})
    right = DataFrame({"g": [0.0, nan, nan, nan, nan, -0.0], "t": ["s"] * 5 + ["u"]})
    result = left.join(right, left_on=["f", "s"], right_on=["g", "t"], how="full")
    assert result.height == 14
    assert [canonical(r) for r in result.rows()] == [canonical((nan, "s"))] * 4 + [(0.0, "s")] + [
        canonical((nan, "s"))
    ] * 8 + [(0.0, "u")]
    assert copysign(1, number(result["f"][4])) == copysign(1, number(result["f"][13])) == -1
    assert_frame_consistent(result)


@pytest.mark.parametrize(
    "dtype,values",
    [
        (Int64, [3, None, 7]),
        (Boolean, [True, None, False]),
        (Float64, [nan, None, -0.0]),
        (String, ["Ї", None, ""]),
        (Categorical, ["猫", None, "猫"]),
    ],
)
def test_nullable_gather_on_both_sides(dtype: DType, values: list[Value]) -> None:
    left = DataFrame({"k": [0, 0, 1], "v": values}, schema={"v": dtype})
    right = DataFrame({"k": [0, 2, 2], "v": values}, schema={"v": dtype})
    result = left.join(right, on="k", how="full")
    assert list(result.schema.items()) == [("k", Int64), ("v", dtype), ("v_right", dtype)]
    expected = [
        (0, values[0], values[0]),
        (0, None, values[0]),
        (1, values[2], None),
        (2, None, None),
        (2, None, values[2]),
    ]
    assert list(map(canonical, result.rows())) == list(map(canonical, expected))
    assert_frame_consistent(result)


@pytest.mark.parametrize(
    ("kwargs", "error", "message"),
    [
        pytest.param(
            {}, SchemaError, "specify either on or both left_on and right_on", id="no-keys"
        ),
        pytest.param(
            {"on": []},
            SchemaError,
            "join keys must be nonempty and unique on each side",
            id="empty-on-list",
        ),
        pytest.param(
            {"left_on": "id"},
            SchemaError,
            "specify either on or both left_on and right_on",
            id="left-key-only",
        ),
        pytest.param(
            {"right_on": "id"},
            SchemaError,
            "specify either on or both left_on and right_on",
            id="right-key-only",
        ),
        pytest.param(
            {"on": "id", "left_on": "id"},
            SchemaError,
            "specify either on or both left_on and right_on",
            id="on-with-left-on",
        ),
        pytest.param(
            {"on": "id", "right_on": "id"},
            SchemaError,
            "specify either on or both left_on and right_on",
            id="on-with-right-on",
        ),
        pytest.param(
            {"on": "id", "how": "outer"},
            ValueError,
            "unsupported join mode: 'outer'",
            id="unsupported-mode",
        ),
        pytest.param(
            {"on": "id", "suffix": None},
            TypeError,
            "suffix must be a string",
            id="nonstring-suffix",
        ),
        pytest.param(
            {"on": "missing", "suffix": None},
            TypeError,
            "suffix must be a string",
            id="suffix-before-lookup",
        ),
        pytest.param(
            {"how": "outer", "suffix": None},
            ValueError,
            "unsupported join mode: 'outer'",
            id="mode-before-suffix",
        ),
        pytest.param(
            {"on": "missing"},
            ColumnNotFoundError,
            "column not found: 'missing'",
            id="missing-shared-key",
        ),
        pytest.param(
            {"left_on": "id", "right_on": "missing"},
            ColumnNotFoundError,
            "column not found: 'missing'",
            id="missing-right-key",
        ),
        pytest.param(
            {"left_on": "id", "right_on": ["id", "v"]},
            SchemaError,
            "join key counts must match",
            id="unequal-key-counts",
        ),
        pytest.param(
            {"on": ["id", "id"]},
            SchemaError,
            "join keys must be nonempty and unique on each side",
            id="duplicate-shared-key",
        ),
        pytest.param(
            {"left_on": ["id", "v"], "right_on": ["id", "id"]},
            SchemaError,
            "join keys must be nonempty and unique on each side",
            id="duplicate-right-key",
        ),
        pytest.param(
            {"on": 2}, TypeError, "join keys must be a name or sequence of names", id="integer-key"
        ),
        pytest.param(
            {"on": b"id"},
            TypeError,
            "join keys must be a name or sequence of names",
            id="bytes-key",
        ),
        pytest.param(
            {"on": {"id"}},
            TypeError,
            "join keys must be a name or sequence of names",
            id="unordered-key-set",
        ),
        pytest.param(
            {"on": ["id", 1]},
            TypeError,
            "join key names must be strings",
            id="nonstring-key-in-list",
        ),
        pytest.param(
            {"on": "id", "suffix": ""},
            SchemaError,
            "duplicate join output name: 'v'",
            id="empty-suffix-collision",
        ),
    ],
)
def test_invalid_arguments(kwargs: dict[str, Any], error: type[Exception], message: str) -> None:
    left = DataFrame({"id": [1], "v": [0.0]})
    right = DataFrame({"id": [1], "v": [-0.0]})
    assert_fails(lambda: left.join(right, **kwargs), error, message, left, right)


@pytest.mark.parametrize(
    ("right_data", "keys"),
    [
        pytest.param({"id": [1.0]}, {"on": "id"}, id="shared-on"),
        pytest.param({"other": [1.0]}, {"left_on": "id", "right_on": "other"}, id="separate-keys"),
        pytest.param(
            {"other": [1], "label": [2]},
            {"left_on": ("id", "v"), "right_on": ("other", "label")},
            id="separate-composite-second-key",
        ),
    ],
)
def test_join_rejects_key_dtype_mismatch(
    right_data: dict[str, list[Value]], keys: dict[str, Any]
) -> None:
    left = DataFrame({"id": [1], "v": [2.0]})
    right = DataFrame(right_data)
    assert_fails(
        lambda: left.join(right, **keys),
        SchemaError,
        "corresponding join keys must have identical dtypes",
        left,
        right,
    )


def test_join_requires_frame_operand() -> None:
    left = DataFrame({"k": [1], "v": [2]})
    assert_fails(
        lambda: left.join(cast(DataFrame, {"k": [1]}), on="k"),
        TypeError,
        "other must be a DataFrame",
        left,
    )


@pytest.mark.parametrize(
    "names",
    [("k", "v", "v_right"), ("k", "v_right", "v")],
    ids=["existing-suffix-last", "existing-suffix-first"],
)
def test_join_rejects_suffix_collisions(names: tuple[str, ...]) -> None:
    left = DataFrame({"k": [1], "v": [2]})
    right = DataFrame({name: [1] for name in names})
    for primary, other in ((left, right), (right, left)):
        assert_fails(
            partial(primary.join, other, on="k"),
            SchemaError,
            "duplicate join output name: 'v_right'",
            primary,
            other,
        )
    assert left.join(left, on="k").rows() == [(1, 2, 2)]


VALUES: dict[DType, st.SearchStrategy[Value]] = {
    Int64: INT_SAMPLES,
    Float64: st.sampled_from(FLOAT_EDGES),
    Boolean: st.booleans(),
    String: st.sampled_from(["", "a", "猫"]),
    Categorical: st.sampled_from(["", "a", "猫"]),
}


type JoinCase = tuple[list[DType], list[Row], list[Row]]


@st.composite
def join_cases(draw: st.DrawFn) -> JoinCase:
    types = draw(st.lists(st.sampled_from(list(DType)), min_size=1, max_size=3))
    row = st.tuples(*(st.none() | VALUES[dtype] for dtype in types))
    a, b = draw(sized_lists(row, 15)), draw(sized_lists(row, 15))
    if a and b and draw(st.booleans()) is True:
        shared = draw(st.sampled_from(a))
        b[-min(2, len(b)) :] = [shared] * min(2, len(b))
    return types, a, b


@given(case=join_cases())
@example(
    case=(
        [Int64, Float64],
        [(INT64_MIN, -0.0), (INT64_MAX, nan), (2**53 + 1, inf), (None, 2.0), (1, -inf)] * 3,
        [(INT64_MIN, 0.0), (INT64_MAX, nan), (2**53 + 1, -inf), (None, 2.0), (1, -inf)] * 3,
    )
)
@settings(
    deadline=None,
    max_examples=120
    if settings.get_current_profile_name() == "dev"
    else settings.get_profile(settings.get_current_profile_name()).max_examples,
)
def test_three_way_equivalence(case: JoinCase) -> None:
    types, a, b = case
    names = [f"k{i}" for i in range(len(types))]
    schema = dict(zip(names, types, strict=True))

    def frame(records: list[Row], payload: str) -> DataFrame:
        columns = {name: [r[i] for r in records] for i, name in enumerate(names)}
        return DataFrame(columns | {payload: range(len(records))}, schema=schema | {payload: Int64})

    left, right = frame(a, "l"), frame(b, "r")
    left_keys, right_keys = (
        [Column.from_list((row[i] for row in records), dtype) for i, dtype in enumerate(types)]
        for records in (a, b)
    )
    ca, cb = (Counter(canonical(key) for key in side if None not in key) for side in (a, b))
    for how in MODES:
        expected = nested_pairs(a, b, how)
        assert hash_join_pairs(left_keys, right_keys, how=how) == expected
        assert sort_merge_join_pairs(left_keys, right_keys, how=how) == expected
        result = left.join(right, on=names, how=how)
        assert list(result.schema.items()) == list((schema | {"l": Int64, "r": Int64}).items())
        rows = []
        for i, j in expected:
            if i is None:
                assert j is not None
                keys = b[j]
            else:
                keys = a[i]
            rows.append(tuple(map(logical_value, (*keys, i, j))))
        assert [tuple(map(logical_value, row)) for row in result.rows()] == rows
        assert_frame_consistent(result)
        if how == "inner":
            assert result.height == sum(n * cb[k] for k, n in ca.items())
        if how in ("left", "full"):
            assert {i for i, _ in expected if i is not None} == set(range(len(a)))
        if how in ("right", "full"):
            assert {j for _, j in expected if j is not None} == set(range(len(b)))
    assert left.equals(frame(a, "l")) and right.equals(frame(b, "r"))


@pytest.mark.parametrize("how", MODES)
def test_against_polars_and_duckdb(how: JoinMode) -> None:
    a: dict[str, list[CellValue]] = {
        "f": [nan, 0.0, None, nan, 1.0, 2.0],
        "s": ["x", "y", "x", "x", "x", None],
        "l": list(range(6)),
    }
    b: dict[str, list[CellValue]] = {
        "g": [0.0, nan, nan, None, 3.0, 2.0],
        "t": ["y", "x", "x", "x", "x", None],
        "r": list(range(6)),
    }
    result = DataFrame(a).join(DataFrame(b), left_on=["f", "s"], right_on=["g", "t"], how=how)
    actual = list(map(canonical, result.rows()))
    assert_frame_consistent(result)
    polars_rows = (
        pl.DataFrame(a)
        .join(pl.DataFrame(b), left_on=["f", "s"], right_on=["g", "t"], how=how, coalesce=False)
        .select(pl.coalesce("f", "g"), pl.coalesce("s", "t"), "l", "r")
        .sort(["l", "r"], nulls_last=True)
        .rows()
    )
    assert actual == list(map(canonical, polars_rows))
    with duckdb.connect() as db:
        db.execute("create table a(f double,s varchar,l integer)")
        db.execute("create table b(g double,t varchar,r integer)")
        db.executemany("insert into a values (?, ?, ?)", list(zip(*a.values(), strict=True)))
        db.executemany("insert into b values (?, ?, ?)", list(zip(*b.values(), strict=True)))
        duck_rows = db.execute(f"""
            select coalesce(f,g), coalesce(s,t), l, r
            from a {how} join b on f=g and s=t
            order by l nulls last, r nulls last
        """).fetchall()
    assert actual == list(map(canonical, duck_rows))


def test_large_interleaved_runs() -> None:
    groups = 1021
    left = Column.from_list(list(reversed(range(groups))) * 4, Int64)
    right = Column.from_list(list(range(groups)) * 3, Int64)
    expected = [
        (i, j * groups + (groups - 1 - i % groups)) for i in range(len(left)) for j in range(3)
    ]
    for algorithm in (hash_join_pairs, sort_merge_join_pairs):
        assert algorithm([left], [right], how="inner") == expected


@pytest.mark.parametrize("how", MODES)
def test_all_nan_keys(how: JoinMode) -> None:
    a, b = [float("nan")] * 3, [float("nan")] * 4
    left = DataFrame({"k": a, "l": range(3)})
    right = DataFrame({"k": b, "r": range(4)})
    expected = [(i, j) for i in range(3) for j in range(4)]
    left_keys = [Column.from_list(a, Float64)]
    right_keys = [Column.from_list(b, Float64)]
    for algorithm in (hash_join_pairs, sort_merge_join_pairs):
        assert algorithm(left_keys, right_keys, how=how) == expected
    result = left.join(right, on="k", how=how)
    assert result.select("l", "r").rows() == expected
    assert all(isnan(number(value)) for value in result["k"].to_list())
    assert_frame_consistent(result)


NAN_COMPOSITE_LEFT: list[Row] = [
    (nan, "a"),
    (1.0, "a"),
    (nan, "b"),
    (2.0, "a"),
    (None, "a"),
    (5.0, "a"),
]
NAN_COMPOSITE_RIGHT: list[Row] = [(2.0, "a"), (nan, "b"), (nan, "a"), (1.0, "a"), (3.0, "a")]
NAN_COMPOSITE_MATCHES: list[Pair] = [(0, 2), (1, 3), (2, 1), (3, 0)]


@pytest.mark.parametrize(
    ("how", "expected"),
    [
        pytest.param("inner", NAN_COMPOSITE_MATCHES, id="inner"),
        pytest.param("left", [*NAN_COMPOSITE_MATCHES, (4, None), (5, None)], id="left"),
        pytest.param("right", [*NAN_COMPOSITE_MATCHES, (None, 4)], id="right"),
        pytest.param("full", [*NAN_COMPOSITE_MATCHES, (4, None), (5, None), (None, 4)], id="full"),
    ],
)
@pytest.mark.parametrize(
    "algorithm",
    [
        pytest.param(hash_join_pairs, id="hash"),
        pytest.param(sort_merge_join_pairs, id="sort-merge"),
    ],
)
def test_nan_keys_order_above_numbers_within_composite_keys(
    algorithm: Callable[..., list[Pair]], how: JoinMode, expected: list[Pair]
) -> None:
    def keys(rows: list[Row]) -> list[Column]:
        return [
            Column.from_list([row[0] for row in rows], Float64),
            Column.from_list([row[1] for row in rows], String),
        ]

    assert nested_pairs(NAN_COMPOSITE_LEFT, NAN_COMPOSITE_RIGHT, how) == expected
    assert algorithm(keys(NAN_COMPOSITE_LEFT), keys(NAN_COMPOSITE_RIGHT), how=how) == expected


@pytest.mark.parametrize(
    "algorithm",
    [
        pytest.param(hash_join_pairs, id="hash"),
        pytest.param(sort_merge_join_pairs, id="sort-merge"),
    ],
)
def test_nan_key_does_not_match_a_larger_number(algorithm: Callable[..., list[Pair]]) -> None:
    left = [Column.from_list([nan, 1.0], Float64), Column.from_list(["a", "a"], String)]
    right = [
        Column.from_list([3.0, 1.0, nan], Float64),
        Column.from_list(["a", "a", "a"], String),
    ]
    assert algorithm(left, right, how="inner") == [(0, 2), (1, 1)]
    assert algorithm(left, right, how="full") == [(0, 2), (1, 1), (None, 0)]


def test_join_accepts_exactly_the_documented_modes() -> None:
    documented = {"inner", "left", "right", "full"}
    candidates = [*sorted(documented), "outer", "cross", "semi", "anti", "INNER", "left "]
    frame = DataFrame({"k": [1]})
    accepted = set()
    for how in candidates:
        try:
            frame.join(frame, on="k", how=how)  # type: ignore[arg-type]
        except ValueError as error:
            assert str(error) == f"unsupported join mode: {how!r}"
        else:
            accepted.add(how)
    assert accepted == documented


JOIN_LEFT = DataFrame({"k": [1, 2, None, 2], "l": ["a", "b", "c", "d"]})
JOIN_RIGHT = DataFrame({"k": [2, 3, 1], "r": [20, 30, 10]})
INVALID_OTHERS = [
    pytest.param(None, id="none"),
    pytest.param(1, id="int"),
    pytest.param("frame", id="str"),
    pytest.param([JOIN_RIGHT], id="list"),
    pytest.param(JOIN_RIGHT["k"], id="series"),
    pytest.param(object(), id="object"),
]


@pytest.mark.parametrize("other", [*INVALID_OTHERS, pytest.param(JOIN_RIGHT.lazy(), id="lazy")])
def test_eager_join_accepts_only_a_frame(other: object) -> None:
    assert_fails(
        lambda: JOIN_LEFT.join(cast(DataFrame, other), on="k"),
        TypeError,
        "other must be a DataFrame",
        JOIN_LEFT,
        JOIN_RIGHT,
    )


@pytest.mark.parametrize("other", INVALID_OTHERS)
def test_lazy_join_rejects_other_operands_when_building(other: object) -> None:
    assert_fails(
        lambda: JOIN_LEFT.lazy().join(cast(DataFrame, other), on="k"),
        TypeError,
        "other must be a LazyFrame or a DataFrame",
        JOIN_LEFT,
        JOIN_RIGHT,
    )


@pytest.mark.parametrize(
    "join",
    [
        pytest.param(lambda: JOIN_LEFT.join(JOIN_RIGHT, on="k", how="left"), id="eager"),
        pytest.param(
            lambda: JOIN_LEFT.lazy().join(JOIN_RIGHT.lazy(), on="k", how="left").collect(),
            id="lazy-lazy",
        ),
        pytest.param(
            lambda: JOIN_LEFT.lazy().join(JOIN_RIGHT, on="k", how="left").collect(optimize=False),
            id="lazy-frame",
        ),
    ],
)
def test_supported_join_operands_give_the_same_rows(join: Callable[[], DataFrame]) -> None:
    result = join()
    assert result.schema == {"k": Int64, "l": String, "r": Int64}
    assert result.rows() == [(1, "a", 10), (2, "b", 20), (None, "c", None), (2, "d", 20)]
