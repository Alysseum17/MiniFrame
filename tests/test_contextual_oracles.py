"""Generated aggregate, window and over trees against independent contextual oracles.

The trees of contextual.py are evaluated by MiniFrame (eager, plain lazy and optimized lazy),
by the plain Python whole-context model of contextual_reference.py and, in the shared value
domain, by Polars. The row-local model of PP4 and the per-group select contract of PP1 stay
separate tests: they cannot evaluate a node that reads other rows of its context.
"""

from collections.abc import Callable
from dataclasses import dataclass
from math import isclose, isnan
from typing import Literal

import polars as pl
import pytest
from contextual import (
    COMPUTED_KEY,
    POLARS_TYPES,
    SCHEMA,
    Case,
    Context,
    Data,
    Domain,
    Node,
    contextual_cases,
    frame_data,
    has_var_or_std,
    miniframe_frame,
    polars_frame,
    to_miniframe,
    to_polars,
    trees,
)
from contextual_reference import Int64Overflow, agg_values, rows_of, select_values
from helpers import assert_fails, assert_frame_consistent
from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import frame_snapshot, result_value

import miniframe as mf
from miniframe import Boolean, Categorical, CellValue, DType, Float64, Int64, String
from miniframe.ops.window import RankMethod

type Mode = Literal["eager", "plain", "optimized"]
type Failure = tuple[type[Exception], str]
type Columns = list[tuple[str, DType, list[CellValue]]]

MODES: tuple[Mode, ...] = ("eager", "plain", "optimized")
OUT = "out"
EXPRESSION_ERRORS = (mf.SchemaError, mf.ShapeError, mf.ComputeError)


def build(frame: mf.DataFrame | mf.LazyFrame, case: Case) -> mf.DataFrame | mf.LazyFrame:
    expr = to_miniframe(case.tree).alias(OUT)
    if case.context == "select":
        return frame.select(expr)
    if case.context == "with_columns":
        return frame.with_columns(expr)
    return frame.group_by(*case.keys).agg(expr)


def run(case: Case, source: mf.DataFrame, mode: Mode) -> mf.DataFrame | Failure:
    try:
        if mode == "eager":
            result = build(source, case)
            assert isinstance(result, mf.DataFrame)
            return result
        query = build(source.lazy(), case)
        assert isinstance(query, mf.LazyFrame)
        return query.collect(optimize=mode == "optimized")
    except EXPRESSION_ERRORS as error:
        return type(error), str(error)


def expected_columns(case: Case) -> Columns | Failure:
    """The ordered schema and cells that the contract requires, from the Python model."""
    rows = rows_of(case.data)
    try:
        if case.context == "agg":
            keys, reduced = agg_values(case.tree, rows, case.keys)
            columns = [
                (name, SCHEMA[name], cells) for name, cells in zip(case.keys, keys, strict=True)
            ]
            return [*columns, (OUT, case.tree.dtype, reduced)]
        cells = select_values(case.tree, rows)
    except Int64Overflow:
        return mf.ComputeError, "Int64 overflow"
    out = (OUT, case.tree.dtype, cells)
    if case.context == "select":
        return [out]
    return [*((name, SCHEMA[name], case.data[name]) for name in SCHEMA), out]


def same_cell(actual: CellValue, expected: CellValue, *, approximate: bool) -> bool:
    if approximate and isinstance(actual, float) and isinstance(expected, float):
        if isnan(actual) or isnan(expected):
            return isnan(actual) and isnan(expected)
        return isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-300)
    return result_value(actual) == result_value(expected) and type(actual) is type(expected)


def assert_matches(result: mf.DataFrame, expected: Columns, *, approximate: bool) -> None:
    assert [(name, dtype) for name, dtype, _ in expected] == list(result.schema.items())
    assert result.columns == [name for name, _, _ in expected]
    assert result.shape == (len(expected[0][2]) if expected else 0, len(expected))
    assert_frame_consistent(result)
    for name, _, cells in expected:
        actual = result[name].to_list()
        assert len(actual) == len(cells), name
        mismatches = [
            (i, a, e)
            for i, (a, e) in enumerate(zip(actual, cells, strict=True))
            if not same_cell(a, e, approximate=approximate)
        ]
        assert not mismatches, (name, mismatches)


def polars_result(case: Case) -> pl.DataFrame:
    """Evaluate the case in Polars under one fixed execution policy.

    Deviation 20: select and with_columns always run as LazyFrame queries. Polars 2.1.0's
    eager path mis-shapes a scalar compared with an over result whose partition is a
    single group of two or more rows, which its lazy path does not.
    """
    frame = polars_frame(case.data)
    expr = to_polars(case.tree)
    if case.context == "agg":
        return frame.group_by(*case.keys, maintain_order=True).agg(expr.alias(OUT))
    wide = pl.repeat(expr, pl.len()) if case.tree.scalar else expr
    if case.context == "select":
        return frame.lazy().select(wide.alias(OUT)).collect()
    return frame.lazy().with_columns(wide.alias(OUT)).collect()


def polars_cell(value: object) -> object:
    """Shared-domain normal form: zero signs differ only in tie choice, which Polars lacks."""
    if isinstance(value, float):
        return 0.0 if value == 0 else value
    return value


def assert_polars_agrees(result: mf.DataFrame, oracle: pl.DataFrame) -> None:
    assert oracle.columns == result.columns
    assert dict(oracle.schema) == {n: POLARS_TYPES[t] for n, t in result.schema.items()}
    assert oracle.height == result.height
    for name, dtype in result.schema.items():
        ours = list(map(polars_cell, result[name].to_list()))
        theirs = list(map(polars_cell, oracle[name].to_list()))
        if dtype is not Float64:
            assert ours == theirs, name
            continue
        for a, b in zip(ours, theirs, strict=True):
            if a is None or b is None:
                assert a is b is None, (name, ours, theirs)
            else:
                assert isinstance(a, float) and isinstance(b, float)
                assert isclose(a, b, rel_tol=1e-9, abs_tol=1e-12), (name, ours, theirs)


def check_case(case: Case) -> None:
    source = miniframe_frame(case.data)
    before = frame_snapshot(source)
    expected = expected_columns(case)
    try:
        results = [run(case, source, mode) for mode in MODES]
    finally:
        assert frame_snapshot(source) == before
    for mode, result in zip(MODES, results, strict=True):
        if isinstance(expected, tuple):
            assert result == expected, mode
            continue
        assert isinstance(result, mf.DataFrame), (mode, result)
        assert_matches(result, expected, approximate=has_var_or_std(case.tree))
    if case.domain == "shared":
        assert isinstance(expected, list), "the shared domain has no failing values"
        eager = results[0]
        assert isinstance(eager, mf.DataFrame)
        assert_polars_agrees(eager, polars_result(case))


DOMAINS: tuple[Domain, ...] = ("shared", "exceptional")


@pytest.mark.parametrize("domain", DOMAINS)
@pytest.mark.parametrize("context", ["select", "agg"])
@settings(deadline=None)
@given(data=st.data())
def test_generated_contextual_trees_match_independent_oracles(
    context: Context, domain: Domain, data: st.DataObject
) -> None:
    check_case(data.draw(contextual_cases(context, domain)))


def col_(name: str) -> Node:
    return Node("col", SCHEMA[name], False, name=name)


def lit_(value: CellValue, dtype: DType) -> Node:
    return Node("lit", dtype, True, value=value)


def agg_(op: str, operand: Node, dtype: DType | None = None) -> Node:
    return Node(op, dtype or operand.dtype, True, (operand,))


def window_(
    op: str,
    operand: Node,
    dtype: DType | None = None,
    *,
    size: int = 0,
    m: int | None = None,
    method: RankMethod = "average",
) -> Node:
    result = dtype or operand.dtype
    return Node(op, result, False, (operand,), size=size, minimum=m, method=method)


def over_(operand: Node, *keys: str) -> Node:
    return Node("over", operand.dtype, False, (operand,), keys=keys)


def binary_(op: str, left: Node, right: Node, dtype: DType) -> Node:
    return Node(op, dtype, left.scalar and right.scalar, (left, right))


A, F = col_("a"), col_("f")
INSTRUCTOR_FORMS = {
    "cum-sum": window_("cum_sum", A),
    "shift-1": window_("shift", A, size=1),
    "sum-over": over_(agg_("sum", A), "k"),
    "max-over": over_(agg_("max", A), "k"),
    "cum-sum-over": over_(window_("cum_sum", A), "k"),
    "rolling-sum-2-1-over": over_(window_("rolling_sum", A, size=2, m=1), "k"),
}
NESTED_FORMS = {
    "arithmetic-before-rolling": window_(
        "rolling_mean", binary_("mul", A, F, Float64), Float64, size=2, m=1
    ),
    "arithmetic-after-window": binary_("sub", window_("cum_max", A), agg_("min", A), Int64),
    "cumulative-reduced-in-group": over_(agg_("max", window_("cum_sum", A)), "k", "j"),
    "shift-of-derived": over_(
        window_("shift", binary_("add", A, lit_(1, Int64), Int64), size=-1), "j"
    ),
    "reduction-of-window": agg_("sum", window_("rolling_sum", A, size=3, m=0)),
    "comparison-with-row": binary_("gt", over_(agg_("mean", A, Float64), "k"), F, Boolean),
    "independent-contextual-subtrees": binary_(
        "add", over_(agg_("count", A, Int64), "k"), window_("rank", A, Int64, method="min"), Int64
    ),
    "scalar-spread-before-reduction": agg_("sum", agg_("sum", A)),
    "scalar-spread-into-window": over_(window_("cum_sum", lit_(1, Int64)), "k"),
    "computed-null-key": over_(agg_("len", A, Int64), COMPUTED_KEY),
    "average-rank-of-ties": over_(window_("rank", col_("p"), Float64, method="average"), "k"),
}
INTERLEAVED: Data = {
    "k": ["x", "y", "x", None, "y", "x", None, "x"],
    "j": [0, 1, 0, 0, None, 1, 0, 0],
    "a": [3, None, -2, 4, 4, 1, None, 0],
    "b": [None] * 8,
    "f": [0.5, -1.5, None, 2.0, 0.0, 4.0, -0.5, 1.0],
    "p": [True, None, False, True, False, None, True, False],
    "s": ["a", "", None, "я", "b", "a", None, "b"],
    "c": ["a", None, "猫", "b", "a", "b", None, "猫"],
}


def frames() -> dict[str, Data]:
    singleton = {name: cells[:1] for name, cells in INTERLEAVED.items()}
    empty: Data = {name: [] for name in INTERLEAVED}
    all_null: Data = {name: [None] * 3 for name in INTERLEAVED}
    return {"interleaved": INTERLEAVED, "singleton": singleton, "empty": empty, "null": all_null}


@pytest.mark.parametrize("data", [pytest.param(d, id=n) for n, d in frames().items()])
@pytest.mark.parametrize("context", ["select", "with_columns"])
@pytest.mark.parametrize(
    "tree",
    [pytest.param(t, id=n) for n, t in (INSTRUCTOR_FORMS | NESTED_FORMS).items()],
)
def test_pinned_contextual_forms(tree: Node, context: Context, data: Data) -> None:
    check_case(Case("shared", context, tree, (), data))


@pytest.mark.parametrize("data", [pytest.param(d, id=n) for n, d in frames().items()])
@pytest.mark.parametrize("keys", [("k",), ("k", "j")], ids=["single-key", "composite-key"])
@pytest.mark.parametrize(
    "tree",
    [
        pytest.param(t, id=n)
        for n, t in (INSTRUCTOR_FORMS | NESTED_FORMS).items()
        if t.scalar and t.op != "over"
    ]
    + [
        pytest.param(agg_("last", window_("rolling_sum", A, size=2, m=1)), id="rolling-last"),
        pytest.param(agg_("first", window_("shift", A, size=1)), id="shift-first"),
        pytest.param(agg_("max", window_("cum_sum", A)), id="cumulative-max"),
        pytest.param(agg_("n_unique", window_("rank", A, Int64, method="min")), id="rank-distinct"),
    ],
)
def test_pinned_grouped_forms(tree: Node, keys: tuple[str, ...], data: Data) -> None:
    check_case(Case("shared", "agg", tree, keys, data))


NULL_STRING = lit_(None, String)
NULL_FIRSTS_COMPARED = binary_(
    "eq",
    agg_("first", window_("cum_min", window_("cum_min", NULL_STRING))),
    over_(agg_("first", window_("cum_min", NULL_STRING)), "k"),
    Boolean,
)
LITERAL_COMPARED_WITH_GROUP_FIRST = binary_(
    "eq", agg_("first", lit_("z", String)), over_(agg_("first", col_("k")), "k"), Boolean
)


def keyed(keys: list[CellValue]) -> Data:
    """A frame with the given keys, j fixed at 0 and every other column null."""
    data: Data = {"k": keys, "j": [0] * len(keys)}
    for name in SCHEMA:
        data.setdefault(name, [None] * len(keys))
    return data


@pytest.mark.parametrize("context", ["select", "with_columns"])
@pytest.mark.parametrize(
    ("tree", "keys", "cells"),
    [
        pytest.param(NULL_FIRSTS_COMPARED, ["x", "x"], [None, None], id="recovered-null"),
        pytest.param(LITERAL_COMPARED_WITH_GROUP_FIRST, ["z", "z"], [True, True], id="one-group"),
        pytest.param(
            LITERAL_COMPARED_WITH_GROUP_FIRST,
            ["z", "x", "z", None],
            [True, False, True, None],
            id="several-groups",
        ),
        pytest.param(LITERAL_COMPARED_WITH_GROUP_FIRST, ["z"], [True], id="singleton"),
        pytest.param(LITERAL_COMPARED_WITH_GROUP_FIRST, [], [], id="empty"),
    ],
)
def test_scalar_compared_with_partitioned_result(
    tree: Node, keys: list[CellValue], cells: list[CellValue], context: Context
) -> None:
    """Design 4.5: the over side has the frame's height, so the comparison has one cell per row.

    The recovered case is the minimized CI counterexample of deviation 20. The values are
    hand-computed: a literal spreads to its context, first() of it is a scalar, and over
    spreads each group's first value back to the group's rows.
    """
    case = Case("shared", context, tree, (), keyed(keys))
    assert select_values(tree, rows_of(case.data)) == cells
    check_case(case)
    oracle = polars_result(case)
    assert oracle.height == len(keys)
    assert oracle.schema[OUT] == pl.Boolean
    assert oracle[OUT].to_list() == cells


def test_reference_model_matches_hand_computed_values() -> None:
    """Hand-written values for the interleaved frame, independent of both engines."""
    rows = rows_of(INTERLEAVED)
    assert select_values(INSTRUCTOR_FORMS["cum-sum-over"], rows) == [3, None, 1, 4, 4, 2, None, 2]
    assert select_values(INSTRUCTOR_FORMS["rolling-sum-2-1-over"], rows) == [
        3,
        None,
        1,
        4,
        4,
        -1,
        4,
        1,
    ]
    assert select_values(INSTRUCTOR_FORMS["sum-over"], rows) == [2, 4, 2, 4, 4, 2, 4, 2]
    assert select_values(NESTED_FORMS["scalar-spread-into-window"], rows) == [
        1,
        1,
        2,
        1,
        2,
        3,
        2,
        4,
    ]
    keys, sums = agg_values(NESTED_FORMS["scalar-spread-before-reduction"], rows, ("k",))
    assert keys == [["x", "y", None]] and sums == [8, 8, 8]


type Build = Callable[[Node], tuple[Node, Context, type[Exception], str]]


@dataclass(frozen=True)
class Invalid:
    build: Build
    over: bool


def nested_window_over(inner: Node) -> tuple[Node, Context, type[Exception], str]:
    tree = over_(window_("shift", inner, size=1), "k")
    return tree, "select", mf.ShapeError, "over cannot be nested inside a partitioned window"


def nested_aggregate_over(inner: Node) -> tuple[Node, Context, type[Exception], str]:
    tree = over_(agg_("count", inner, Int64), "j")
    return tree, "select", mf.ShapeError, "over cannot be nested inside a grouped aggregate"


def over_inside_agg(inner: Node) -> tuple[Node, Context, type[Exception], str]:
    tree = agg_("n_unique", inner, Int64)
    return tree, "agg", mf.ShapeError, "over cannot be nested inside a grouped aggregate"


def row_root_in_agg(inner: Node) -> tuple[Node, Context, type[Exception], str]:
    tree = Node("is_null", Boolean, inner.scalar, (inner,))
    return tree, "agg", mf.ShapeError, "expected an aggregate at the root of the expression"


def row_root_over(inner: Node) -> tuple[Node, Context, type[Exception], str]:
    tree = over_(Node("is_not_null", Boolean, inner.scalar, (inner,)), "k")
    return tree, "select", mf.ShapeError, "over requires a root aggregation or window operation"


INVALID = {
    "nested-over-in-window-over": Invalid(nested_window_over, over=True),
    "nested-over-in-aggregate-over": Invalid(nested_aggregate_over, over=True),
    "over-in-grouped-aggregate": Invalid(over_inside_agg, over=True),
    "row-local-root-in-agg": Invalid(row_root_in_agg, over=False),
    "row-local-root-in-over": Invalid(row_root_over, over=False),
}
NUMERIC_REDUCTIONS = {
    "sum": "sum",
    "mean": "mean",
    "std": "std",
    "var": "var",
    "cum_sum": "sum",
    "rolling_sum": "sum",
    "rolling_mean": "mean",
}


@pytest.mark.parametrize("kind", INVALID)
@settings(deadline=None)
@given(data=st.data())
def test_generated_invalid_contextual_structures(kind: str, data: st.DataObject) -> None:
    frame = data.draw(frame_data("shared"))
    invalid = INVALID[kind]
    dtype = data.draw(st.sampled_from([Int64, Float64, Boolean, String, Categorical]))
    inner = data.draw(trees(dtype, data.draw(st.integers(1, 3)), over=False, domain="shared"))
    if invalid.over:
        inner = over_(window_("shift", inner, size=data.draw(st.integers(-2, 2))), "k")
    tree, context, error, message = invalid.build(inner)
    keys = ("k",) if context == "agg" else ()
    assert_invalid(Case("shared", context, tree, keys, frame), error, message)


@pytest.mark.parametrize("op", NUMERIC_REDUCTIONS)
@settings(deadline=None)
@given(data=st.data(), dtype=st.sampled_from([Boolean, String, Categorical]))
def test_generated_non_numeric_reductions(op: str, data: st.DataObject, dtype: DType) -> None:
    frame = data.draw(frame_data("shared"))
    scalar = op in ("sum", "mean", "std", "var")
    context: Context = "agg" if scalar and data.draw(st.booleans()) else "select"
    levels = data.draw(st.integers(1, 3))
    inner = data.draw(trees(dtype, levels, over=context != "agg", domain="shared"))
    tree = Node(op, Float64, scalar, (inner,), size=2)
    message = f"{NUMERIC_REDUCTIONS[op]} requires a numeric operand, got {dtype.value}"
    keys = ("j",) if context == "agg" else ()
    assert_invalid(Case("shared", context, tree, keys, frame), mf.SchemaError, message)


def assert_invalid(case: Case, error: type[Exception], message: str) -> None:
    source = miniframe_frame(case.data)

    def attempt(mode: Mode) -> Callable[[], object]:
        def call() -> object:
            if mode == "eager":
                return build(source, case)
            query = build(source.lazy(), case)
            assert isinstance(query, mf.LazyFrame)
            return query.collect(optimize=mode == "optimized")

        return call

    for mode in MODES:
        assert_fails(attempt(mode), error, message, source)
