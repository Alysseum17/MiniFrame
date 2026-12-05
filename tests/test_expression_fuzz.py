from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from math import isnan
from typing import Literal, cast

import pytest
from helpers import assert_frame_consistent
from hypothesis import given
from hypothesis import strategies as st
from strategies import expression_height, expression_value, frame_snapshot, make_frame, values

import miniframe as mf
from miniframe import Boolean, CellValue, DType, Expr, Float64, Int64, String, col, lit
from miniframe.ops.window import RankMethod

type Context = Literal[
    "select", "with_columns", "filter", "sort", "agg", "aggregate_over", "window_over"
]
type FrameInputs = tuple[int, dict[str, DType], dict[str, list[CellValue]]]
type Failure = tuple[type[Exception], str]

CONTEXTS: tuple[Context, ...] = (
    "select",
    "with_columns",
    "filter",
    "sort",
    "agg",
    "aggregate_over",
    "window_over",
)
EXPRESSION_ERRORS = (mf.SchemaError, mf.ShapeError, mf.ComputeError)
OUTPUT = "@result"
KEY = "@group"
SCRATCH = "@scratch"
MISSING = "@missing"
NAMES = st.text(alphabet="abXYZ_09 é猫", max_size=5)
AGGREGATES = (
    Expr.sum,
    Expr.mean,
    Expr.min,
    Expr.max,
    Expr.count,
    Expr.len,
    Expr.n_unique,
    Expr.std,
    Expr.var,
    Expr.first,
    Expr.last,
)
CUMULATIVE = (Expr.cum_sum, Expr.cum_min, Expr.cum_max)
ROLLING = (Expr.rolling_sum, Expr.rolling_mean, Expr.rolling_min, Expr.rolling_max)
BINARY = (
    Expr.__add__,
    Expr.__sub__,
    Expr.__mul__,
    Expr.__truediv__,
    Expr.__eq__,
    Expr.__ne__,
    Expr.__lt__,
    Expr.__le__,
    Expr.__gt__,
    Expr.__ge__,
    Expr.__and__,
    Expr.__or__,
)
UNARY = (Expr.__neg__, Expr.__invert__, Expr.is_null, Expr.is_not_null)


@st.composite
def schema_inputs(draw: st.DrawFn) -> FrameInputs:
    height = draw(expression_height())
    width = draw(st.integers(0, 5))
    names = draw(st.lists(NAMES, min_size=width, max_size=width, unique=True))
    schema = {name: draw(st.sampled_from(tuple(DType))) for name in names}
    return height, schema, {name: draw(values(dtype, height)) for name, dtype in schema.items()}


@st.composite
def literals(draw: st.DrawFn) -> Expr:
    dtype = draw(st.sampled_from([*DType, None]))
    if dtype is None:
        return lit(None)
    value = draw(st.none() | expression_value(dtype))
    return lit(value).cast(dtype) if value is None or dtype is mf.Categorical else lit(value)


@st.composite
def contextual(draw: st.DrawFn, operand: Expr, family: str, *, total: bool = False) -> Expr:
    numeric = operand.is_null().cast(Int64) if total else operand
    if family == "aggregate":
        reduce = draw(st.sampled_from(AGGREGATES))
        if total and reduce in (Expr.sum, Expr.mean, Expr.std, Expr.var):
            operand = numeric
        return reduce(operand)
    if family == "cumulative":
        operation = draw(st.sampled_from(CUMULATIVE))
        return operation(numeric if operation is Expr.cum_sum else operand)
    if family == "rolling":
        size = draw(st.integers(1, 5))
        minimum = draw(st.none() | st.integers(0, size))
        roll = draw(st.sampled_from(ROLLING))
        return roll(
            numeric if roll in (Expr.rolling_sum, Expr.rolling_mean) else operand, size, minimum
        )
    if family == "rank":
        methods: tuple[RankMethod, ...] = ("average", "min", "max", "dense", "ordinal")
        method = draw(st.sampled_from(methods))
        return operand.rank(method, descending=draw(st.booleans()))
    assert family == "shift"
    return operand.shift(draw(st.integers(-5, 5)))


WINDOWS = ("cumulative", "rolling", "rank", "shift")


@st.composite
def general_trees(
    draw: st.DrawFn, names: Sequence[str], key: Expr, depth: int, *, root: bool = True
) -> Expr:
    if depth == 0 or (not root and draw(st.integers(0, 3)) == 0):
        if names and draw(st.integers(0, 2)) > 0:
            return col(draw(st.sampled_from([*names, MISSING])))
        return draw(literals())

    operation = draw(
        st.sampled_from(("binary", "unary", "cast", "fill", "aggregate", *WINDOWS, "over"))
    )
    operand = draw(general_trees(names, key, depth - 1, root=False))
    if operation == "binary":
        other = draw(general_trees(names, key, depth - 1, root=False))
        expr = draw(st.sampled_from(BINARY))(operand, other)
    elif operation == "unary":
        expr = draw(st.sampled_from(UNARY))(operand)
    elif operation == "cast":
        expr = operand.cast(draw(st.sampled_from(tuple(DType))))
    elif operation == "fill":
        dtype = draw(st.sampled_from(tuple(DType)))
        expr = operand.fill_null(draw(st.none() | expression_value(dtype)))
    elif operation == "over":
        family = draw(st.sampled_from(("aggregate", *WINDOWS)))
        grouped = draw(contextual(operand, family))
        expr = grouped.over(draw(st.sampled_from([key, col(MISSING)])))
    else:
        expr = draw(contextual(operand, operation))
    return expr.alias("inner") if draw(st.booleans()) else expr


def run_context[F: (mf.DataFrame, mf.LazyFrame)](
    frame: F, context: Context, expr: Expr, key: Expr
) -> F:
    output = expr.alias(OUTPUT)
    if context == "with_columns":
        return frame.with_columns(output)
    if context == "filter":
        return frame.filter(expr)
    if context == "sort":
        return frame.sort(expr, descending=True, nulls_last=True)
    if context == "agg":
        return frame.group_by(key).agg(output)
    return frame.select(output)


def expected_names(source: mf.DataFrame, context: Context) -> list[str]:
    if context == "with_columns":
        return [*source.columns, OUTPUT]
    if context in ("filter", "sort"):
        return source.columns
    if context == "agg":
        return [KEY, OUTPUT]
    return [OUTPUT]


def outcome(run: Callable[[], mf.DataFrame]) -> mf.DataFrame | Failure:
    try:
        return run()
    except EXPRESSION_ERRORS as error:
        return type(error), str(error)


def check_results(
    source: mf.DataFrame,
    context: Context,
    expr: Expr,
    key: Expr,
    *,
    group_count: int = 0,
    must_succeed: bool = False,
    expected_error: Failure | None = None,
) -> None:
    before = frame_snapshot(source)
    names = expected_names(source, context)
    lazy = source.lazy().with_columns((lit(2) + 3).alias(SCRATCH)).filter(lit(True))
    query = run_context(lazy, context, expr, key).select(*names)
    try:
        eager = outcome(lambda: run_context(source, context, expr, key))
        if expected_error is not None:
            assert eager == expected_error
        if must_succeed:
            assert isinstance(eager, mf.DataFrame), eager

        results = [
            eager,
            *(outcome(partial(query.collect, optimize=flag)) for flag in (False, True)),
        ]
        for result in results:
            if isinstance(eager, tuple):
                assert result == eager
                continue
            assert isinstance(result, mf.DataFrame), result
            assert result.columns == names
            assert list(result.schema) == names
            assert len(set(result.columns)) == result.width == len(names)
            if context == "filter":
                assert result.height <= source.height
            elif context == "agg":
                assert result.height == group_count
            else:
                assert result.height == source.height
            if context in ("filter", "sort"):
                assert result.schema == source.schema
            for name, dtype in result.schema.items():
                assert isinstance(dtype, DType)
                assert result[name].dtype is dtype
                assert len(result[name]) == result.height
            assert_frame_consistent(result)

        if isinstance(eager, mf.DataFrame):
            expected = frame_snapshot(eager)[:3]
            for result in results[1:]:
                assert isinstance(result, mf.DataFrame)
                assert frame_snapshot(result)[:3] == expected
    finally:
        assert frame_snapshot(source) == before


@pytest.mark.parametrize("context", CONTEXTS)
@given(inputs=schema_inputs(), data=st.data())
def test_pp6_generated_schemas_and_expression_contexts(
    context: Context, inputs: FrameInputs, data: st.DataObject
) -> None:
    source = make_frame(*inputs)
    assert source.shape == (inputs[0], len(inputs[1]))
    assert list(source.schema.items()) == list(inputs[1].items())
    if source.columns:
        name = data.draw(st.sampled_from(source.columns))
        leaf = col(name)
        key_values = inputs[2][name]
        if data.draw(st.booleans()):
            key = leaf.is_null()
            key_values = [value is None for value in key_values]
        else:
            key = leaf
    else:
        leaf = data.draw(literals()).is_not_null()
        key = lit(1)
        key_values = [1] * source.height
    key = key.alias(KEY)
    group_count = len(
        {"NaN" if type(value) is float and isnan(value) else value for value in key_values}
    )

    family = (
        "aggregate" if context in ("agg", "aggregate_over") else data.draw(st.sampled_from(WINDOWS))
    )
    safe_operand = leaf.fill_null(None)
    if source.columns and data.draw(st.booleans()) is True:
        peer = col(data.draw(st.sampled_from(source.columns)))
        safe_operand = ~leaf.is_not_null() | (peer.is_null() & lit(None))
    if context in ("agg", "aggregate_over", "window_over") and data.draw(st.booleans()):
        inner_family = data.draw(st.sampled_from(("aggregate", *WINDOWS)))
        safe_operand = data.draw(contextual(safe_operand, inner_family, total=True))
    safe = data.draw(contextual(safe_operand, family, total=True))
    general = data.draw(general_trees(source.columns, key, 3))
    if context in ("agg", "aggregate_over", "window_over"):
        general = data.draw(contextual(general, family))
    if context in ("aggregate_over", "window_over"):
        safe = safe.alias("partitioned").over(key)
        general = general.over(key)
    if context == "filter":
        safe = safe.is_not_null()
        if data.draw(st.booleans()):
            general = general.is_not_null()

    check_results(source, context, safe, key, group_count=group_count, must_succeed=True)
    check_results(source, context, general, key, group_count=group_count)


@dataclass(frozen=True)
class InvalidArgument:
    build: Callable[[Expr, int], Expr]
    error: type[Exception]
    message: str


BAD_ARGUMENTS = (
    InvalidArgument(lambda x, n: x.rolling_sum(-n), ValueError, "window_size must be positive"),
    InvalidArgument(
        lambda x, n: x.rolling_mean(n, n + 1),
        ValueError,
        "min_periods must be between zero and window_size",
    ),
    InvalidArgument(
        lambda x, _: x.rolling_max(True),
        TypeError,
        "window_size and min_periods must be built-in integers",
    ),
    InvalidArgument(
        lambda x, _: x.shift(True), TypeError, "shift offset must be a built-in integer"
    ),
    InvalidArgument(
        lambda x, _: x.rank(cast(RankMethod, "random")),
        ValueError,
        "unsupported ranking method: 'random'",
    ),
    InvalidArgument(
        lambda x, _: x.rank(descending=cast(bool, "bad")), TypeError, "descending must be a bool"
    ),
    InvalidArgument(
        lambda x, _: x.cast(cast(DType, "Float32")),
        mf.SchemaError,
        "unsupported cast dtype: 'Float32'",
    ),
    InvalidArgument(
        lambda x, _: x.sum().over(), ValueError, "over requires at least one grouping key"
    ),
    InvalidArgument(
        lambda x, _: x.shift(1).over(cast(str, 0)),
        TypeError,
        "grouping keys must be strings or expressions",
    ),
    InvalidArgument(
        lambda x, _: (x + 1).over(KEY),
        mf.ShapeError,
        "over requires a root aggregation or window operation",
    ),
    InvalidArgument(lambda _, n: lit(2**63 + n), mf.ComputeError, "Int64 overflow"),
)


@pytest.mark.parametrize(
    "argument",
    BAD_ARGUMENTS,
    ids=[
        "window-size",
        "window-minimum",
        "window-type",
        "shift-type",
        "rank-method",
        "rank-type",
        "cast-target",
        "over-no-keys",
        "over-key-type",
        "over-root",
        "literal-range",
    ],
)
@given(name=NAMES, size=st.integers(1, 8))
def test_pp6_documented_construction_errors(
    argument: InvalidArgument, name: str, size: int
) -> None:
    with pytest.raises(argument.error) as caught:
        argument.build(col(name), size)
    assert (type(caught.value), str(caught.value)) == (argument.error, argument.message)


@pytest.mark.parametrize(
    ("context", "expr", "error", "message"),
    [
        ("select", col("text") + 1, mf.SchemaError, "expected numeric dtype, got String"),
        ("with_columns", col("flag") - True, mf.SchemaError, "expected numeric dtype, got Boolean"),
        ("filter", col("a") & True, mf.SchemaError, "expected Boolean dtype, got Int64"),
        ("filter", col("a"), mf.SchemaError, "filter predicate must be Boolean"),
        ("sort", col("text") < col("a"), mf.SchemaError, "cannot compare String with Int64"),
        ("select", col("flag").cast(Float64), mf.ComputeError, "cannot cast Boolean to Float64"),
        (
            "select",
            lit("not a number").cast(Int64),
            mf.ComputeError,
            "String to Int64 at position 0: expected a decimal integer",
        ),
        (
            "filter",
            col(MISSING).is_null(),
            mf.ColumnNotFoundError,
            f"column not found: {MISSING!r}",
        ),
        ("sort", lit(None), mf.SchemaError, "an untyped null needs a dtype to broadcast"),
        (
            "agg",
            col("a").shift(1),
            mf.ShapeError,
            "expected an aggregate at the root of the expression",
        ),
        (
            "aggregate_over",
            col("a").sum().over(MISSING),
            mf.ColumnNotFoundError,
            f"column not found: {MISSING!r}",
        ),
        (
            "aggregate_over",
            col("a").sum().over(col("a").min()),
            mf.ShapeError,
            "over keys cannot contain an aggregation or over",
        ),
        (
            "window_over",
            col("a").shift(1).over("a").rank().over("a"),
            mf.ShapeError,
            "over cannot be nested inside a partitioned window",
        ),
    ],
)
@pytest.mark.parametrize("height", [0, 3])
def test_pp6_ill_typed_expressions_fail_in_public_context(
    context: Context, expr: Expr, error: type[Exception], message: str, height: int
) -> None:
    source = mf.DataFrame(
        {"a": [0] * height, "text": ["bad"] * height, "flag": [True] * height},
        schema={"a": Int64, "text": String, "flag": Boolean},
    )
    check_results(source, context, expr, col("a").alias(KEY), expected_error=(error, message))


@pytest.mark.parametrize(
    ("key", "error", "message"),
    [
        (col(MISSING), mf.ColumnNotFoundError, f"column not found: {MISSING!r}"),
        (lit(None), mf.SchemaError, "an untyped null needs a dtype to broadcast"),
    ],
)
def test_pp6_group_by_rejects_invalid_keys(key: Expr, error: type[Exception], message: str) -> None:
    frame = mf.DataFrame({"x": [1, 2]})
    check_results(frame, "agg", col("x").sum(), key.alias(KEY), expected_error=(error, message))


@given(inputs=schema_inputs(), data=st.data())
def test_pp6_lazy_preserves_the_first_generated_expression_error(
    inputs: FrameInputs, data: st.DataObject
) -> None:
    source = make_frame(*inputs)
    before = frame_snapshot(source)
    expr = data.draw(general_trees(source.columns, lit(0), 3))
    first = expr.alias(OUTPUT)
    second = col(MISSING).alias("@later")
    query = source.lazy().with_columns(first, second).filter(lit(False)).select(*source.columns)
    try:
        expected = outcome(lambda: source.with_columns(first, second))
        assert isinstance(expected, tuple)
        for optimize in (False, True):
            assert outcome(partial(query.collect, optimize=optimize)) == expected
    finally:
        assert frame_snapshot(source) == before


@pytest.mark.parametrize("fault", ["dtype", "name", "missing", "length", "cell"])
@given(name=NAMES, dtype=st.sampled_from(tuple(DType)), height=expression_height())
def test_pp6_invalid_schemas(fault: str, name: str, dtype: DType, height: int) -> None:
    schema = {name: dtype}
    data: dict[str, list[CellValue]] = {name: [None] * height}
    error: type[Exception] = mf.SchemaError
    if fault == "dtype":
        schema[name] = cast(DType, "unknown")
        message = f"invalid dtype for {name!r}"
    elif fault == "name":
        schema[cast(str, 0)] = dtype
        message = "column name must be a string"
    elif fault == "missing":
        schema[MISSING] = dtype
        message = f"schema column missing from data: {MISSING!r}"
    elif fault == "length":
        schema[MISSING] = dtype
        data[MISSING] = [None] * (height + 1)
        error = mf.ShapeError
        message = "columns must have equal lengths"
    else:
        schema[name] = Int64
        data[name] = [False, *data[name]]
        message = "Int64 cannot store bool at position 0"

    before = (schema.copy(), {key: cells[:] for key, cells in data.items()})
    with pytest.raises(error) as caught:
        mf.DataFrame(data, schema=schema)
    assert (type(caught.value), str(caught.value)) == (error, message)
    assert (schema, data) == before
