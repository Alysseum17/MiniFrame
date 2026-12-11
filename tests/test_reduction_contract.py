from array import array
from collections.abc import Callable, Sequence
from decimal import ROUND_UP, FloatOperation, localcontext
from fractions import Fraction
from functools import partial
from itertools import permutations
from math import copysign, inf, isclose, isfinite, isnan, nan, ulp
from statistics import stdev, variance
from sys import float_info

import pytest
from helpers import number
from hypothesis import example, given
from hypothesis import strategies as st

from miniframe import (
    Boolean,
    Categorical,
    CellValue,
    ComputeError,
    DataFrame,
    DType,
    Expr,
    Float64,
    Int64,
    InvariantViolation,
    SchemaError,
    String,
    col,
)
from miniframe.column import Column
from miniframe.dtype import INT64_MAX, INT64_MIN
from miniframe.kernels import aggregate
from miniframe.kernels.aggregate import AggregateOp, Extreme, reduction_spec
from miniframe.ops import window
from miniframe.ops.groupby import Partition, reduce_groups

X = col("x")
BOUNDARY_INTS = [
    INT64_MIN,
    INT64_MIN + 1,
    -(2**62),
    -(2**62) + 1,
    -1,
    0,
    1,
    2**62 - 1,
    2**62,
    INT64_MAX - 1,
    INT64_MAX,
]
INTS = st.sampled_from(BOUNDARY_INTS) | st.integers(INT64_MIN, INT64_MAX)
FLOATS = (
    st.sampled_from(
        [
            nan,
            inf,
            -inf,
            0.0,
            -0.0,
            float_info.max,
            -float_info.max,
            5e-324,
            -5e-324,
            1e300,
            -1e300,
            1.0,
            1.0 + 2**-52,
        ]
    )
    | st.floats()
)
CELLS: dict[DType, st.SearchStrategy[CellValue]] = {
    Int64: INTS,
    Float64: FLOATS,
    Boolean: st.booleans(),
    String: st.text(max_size=8),
    Categorical: st.sampled_from(["", "a", "z", "Київ"]),
}
APPLICABILITY = [
    ("sum", True, True),
    ("mean", False, True),
    ("min", True, True),
    ("max", True, True),
    ("count", False, False),
    ("len", False, False),
    ("n_unique", False, False),
    ("std", False, False),
    ("var", False, False),
    ("first", False, False),
    ("last", False, False),
]


def frame(values: Sequence[CellValue], dtype: DType = Int64) -> DataFrame:
    return DataFrame({"k": [0] * len(values), "x": values}, schema={"k": Int64, "x": dtype})


def grouped(df: DataFrame, expr: Expr) -> DataFrame:
    return df.group_by("k").agg(expr)


def spread(df: DataFrame, expr: Expr) -> DataFrame:
    return df.select(expr.over("k"))


def integer_sum(values: list[int]) -> int:
    total = sum(values)
    if not INT64_MIN <= total <= INT64_MAX:
        raise ComputeError("Int64 overflow")
    return total


def output_dtype(dtype: DType, op: str) -> DType:
    if op in {"mean", "var", "std"}:
        return Float64
    if op in {"count", "len", "n_unique"}:
        return Int64
    return dtype


def model(values: Sequence[CellValue], dtype: DType, op: str) -> CellValue:
    valid = [value for value in values if value is not None]
    match op:
        case "len":
            return len(values)
        case "count":
            return len(valid)
        case "first" | "last":
            return values[0 if op == "first" else -1] if values else None
        case "n_unique":
            return len({v for v in values if not is_nan(v)}) + any(map(is_nan, values))
        case "min" | "max":
            choose = min if op == "min" else max
            return choose(valid, key=lambda v: (True, 0) if is_nan(v) else (False, v), default=None)
        case "sum" | "mean" | "var" | "std":
            if dtype not in (Int64, Float64):
                raise SchemaError(f"{op} requires a numeric operand, got {dtype.value}")
            if op == "sum" and dtype is Int64:
                integers = [v for v in valid if isinstance(v, int)]
                assert len(integers) == len(valid)
                return integer_sum(integers)
            numbers = [number(v) for v in valid]
            if op == "mean" and not valid:
                return None
            if op in ("var", "std"):
                if len(valid) < 2:
                    return None
                if not all(map(isfinite, numbers)):
                    return nan
                try:
                    return float((variance if op == "var" else stdev)(numbers))
                except OverflowError:
                    return inf
            if any(map(is_nan, valid)) or (inf in valid and -inf in valid):
                return nan
            if inf in valid:
                return inf
            if -inf in valid:
                return -inf
            total = sum(map(Fraction, numbers), Fraction(0))
            if op == "mean":
                total /= len(valid)
            try:
                return float(total)
            except OverflowError:
                return -inf if total < 0 else inf
    raise AssertionError(op)


def is_nan(value: CellValue) -> bool:
    return isinstance(value, float) and isnan(value)


def assert_value(actual: CellValue, expected: CellValue, op: str) -> None:
    assert type(actual) is type(expected)
    if is_nan(expected):
        assert is_nan(actual)
    elif expected == 0.0 and type(expected) is float:
        assert actual == 0.0
        assert copysign(1.0, actual) == copysign(1.0, expected)
    elif op in ("var", "std") and isinstance(expected, float) and isfinite(expected):
        assert isclose(number(actual), expected, rel_tol=8 * ulp(1.0), abs_tol=ulp(expected))
    else:
        assert actual == expected


def assert_column(result: DataFrame, dtype: DType, expected: list[CellValue], op: str) -> None:
    series = result["x"]
    assert series.dtype is dtype
    assert len(series) == len(expected)
    for value, wanted in zip(series.to_list(), expected, strict=True):
        assert_value(value, wanted, op)


@pytest.mark.parametrize(
    "order", list(permutations(range(3))), ids=lambda order: "".join(map(str, order))
)
def test_h2_integer_sum_does_not_depend_on_row_order(order: tuple[int, int, int]) -> None:
    values = [2**62, 2**62, -(2**62)]
    df = frame([values[i] for i in order])
    assert grouped(df, X.sum()).rows() == [(0, 2**62)]


@st.composite
def permuted_ints(draw: st.DrawFn) -> tuple[list[int | None], list[int | None]]:
    cancellations = st.tuples(st.integers(2**62, INT64_MAX), INTS).map(
        lambda pair: [pair[0], pair[1], -pair[0], None]
    )
    values = draw(st.lists(st.none() | INTS, max_size=12) | cancellations)
    return values, draw(st.permutations(values))


@given(case=permuted_ints())
@example(case=([2**62, 2**62, -(2**62)], [2**62, -(2**62), 2**62]))
@example(case=([INT64_MIN, -1, None, 1], [1, None, INT64_MIN, -1]))
@example(case=([INT64_MAX, 1], [1, INT64_MAX]))
@example(case=([INT64_MIN, -1], [-1, INT64_MIN]))
def test_pp2_permutation_invariance(case: tuple[list[int | None], list[int | None]]) -> None:
    values, permutation = case
    count = sum(v is not None for v in values)
    total = sum(v for v in values if v is not None)
    for ordered in (values, permutation):
        df = frame(ordered)
        size = max(1, len(ordered))
        roll = X.rolling_sum(size, count)
        calls = (
            df["x"].sum,
            partial(df.select, X.sum()),
            partial(grouped, df, X.sum()),
            partial(spread, df, X.sum()),
            partial(df.select, roll),
        )
        if not INT64_MIN <= total <= INT64_MAX:
            for call in calls:
                with pytest.raises(ComputeError, match="^Int64 overflow$"):
                    call()
        else:
            assert df["x"].sum() == total
            assert_column(df.select(X.sum()), Int64, [total] * len(ordered), "sum")
            assert_column(grouped(df, X.sum()), Int64, [total] if ordered else [], "sum")
            assert_column(spread(df, X.sum()), Int64, [total] * len(ordered), "sum")
            running_counts = [
                sum(v is not None for v in ordered[: i + 1]) for i in range(len(ordered))
            ]
            assert_column(
                df.select(roll),
                Int64,
                [total if n >= count else None for n in running_counts],
                "sum",
            )


@pytest.mark.parametrize(
    ("op", "cumulative", "rolling"), APPLICABILITY, ids=[r[0] for r in APPLICABILITY]
)
@pytest.mark.parametrize("dtype", list(DType), ids=lambda dtype: dtype.value)
@given(data=st.data())
def test_pp3_reduction_contract(
    op: str, cumulative: bool, rolling: bool, dtype: DType, data: st.DataObject
) -> None:
    values = data.draw(
        st.lists(st.none() | CELLS[dtype], max_size=12) | st.lists(st.none(), max_size=6)
    )
    df = frame(values, dtype)
    expr = getattr(X, op)()
    series_call = getattr(df["x"], op)
    dtype_out = output_dtype(dtype, op)
    calls = (df.select, partial(grouped, df), partial(spread, df))
    try:
        expected = model(values, dtype, op)
    except (ComputeError, SchemaError) as error:
        with pytest.raises(type(error)) as caught:
            series_call()
        assert str(caught.value) == str(error)
        for call in calls:
            with pytest.raises(type(error)) as caught:
                call(expr)
            assert str(caught.value) == str(error)
    else:
        assert_value(series_call(), expected, op)
        counts = (len(values), int(bool(values)), len(values))
        results = (call(expr) for call in calls)
        for result, count in zip(results, counts, strict=True):
            assert_column(result, dtype_out, [expected] * count, op)

    if cumulative:
        prefix = getattr(X, f"cum_{op}")()

        def prefixes() -> list[CellValue]:
            model([], dtype, op)
            return [
                None if v is None else model(values[: i + 1], dtype, op)
                for i, v in enumerate(values)
            ]

        assert_window(df, prefix, dtype_out, op, prefixes)
    if rolling:
        size = data.draw(st.integers(1, len(values) + 3))
        minimum = data.draw(st.none() | st.integers(0, size))
        window = getattr(X, f"rolling_{op}")(size, minimum)

        def windows() -> list[CellValue]:
            model([], dtype, op)
            result = []
            for i in range(len(values)):
                cells = values[max(0, i - size + 1) : i + 1]
                threshold = size if minimum is None else minimum
                result.append(
                    model(cells, dtype, op)
                    if sum(v is not None for v in cells) >= threshold
                    else None
                )
            return result

        assert_window(df, window, dtype_out, op, windows)


def assert_window(
    df: DataFrame, expr: Expr, dtype: DType, op: str, model_values: Callable[[], list[CellValue]]
) -> None:
    try:
        expected = model_values()
    except (ComputeError, SchemaError) as error:
        with pytest.raises(type(error)) as caught:
            df.select(expr)
        assert str(caught.value) == str(error)
    else:
        assert_column(df.select(expr), dtype, expected, op)


@pytest.mark.parametrize("op", ["mean", "var", "std"])
@pytest.mark.parametrize("run", [grouped, spread], ids=["group-by", "over"])
@pytest.mark.parametrize("values", [[], [True, False]], ids=["empty", "nonempty"])
def test_grouped_boolean_numeric_rejection(
    op: str, run: Callable[[DataFrame, Expr], DataFrame], values: list[bool]
) -> None:
    df = frame(values, Boolean)
    with pytest.raises(SchemaError, match=f"^{op} requires a numeric operand, got Boolean$"):
        run(df, getattr(X, op)())
    assert df.equals(frame(values, Boolean))


@pytest.mark.parametrize("op", ["sum", "mean"])
@pytest.mark.parametrize("dtype", [String, Categorical], ids=lambda dtype: dtype.value)
def test_rolling_rejects_nonnumeric_text(op: str, dtype: DType) -> None:
    values = ["a", None, "b"]
    df = frame(values, dtype)
    with pytest.raises(SchemaError, match=f"^{op} requires a numeric operand, got {dtype.value}$"):
        df.select(getattr(X, f"rolling_{op}")(2))
    assert df.equals(frame(values, dtype))


@pytest.mark.parametrize("op", ["min", "max"])
@pytest.mark.parametrize("first", [0.0, -0.0], ids=["positive-first", "negative-first"])
def test_extrema_keep_the_first_tied_zero(op: str, first: float) -> None:
    df = frame([first, -first, -first], Float64)
    expr = getattr(X, op)()
    assert_value(getattr(df["x"], op)(), first, op)
    assert_column(df.select(expr), Float64, [first] * 3, op)
    assert_column(grouped(df, expr), Float64, [first], op)
    assert_column(spread(df, expr), Float64, [first] * 3, op)
    assert_column(df.select(getattr(X, f"cum_{op}")()), Float64, [first] * 3, op)
    assert_column(df.select(getattr(X, f"rolling_{op}")(2, 1)), Float64, [first, first, -first], op)


@pytest.mark.parametrize("op", ["var", "std"])
@pytest.mark.parametrize("context", ["series", "select", "group-by", "over", "group-local"])
@pytest.mark.parametrize(
    "values",
    [[1.0, 1.0 + 2**-52], [1e15, 1e15 + 0.25, 1e15 + 0.5], [-1e200, 1e200]],
    ids=["adjacent-floats", "large-offset", "variance-overflows-before-root"],
)
def test_moments_own_precision_across_contexts(op: str, values: list[float], context: str) -> None:
    df = frame(values, Float64)
    expr = getattr(X, op)()
    expected = model(values, Float64, op)
    with localcontext(prec=3, rounding=ROUND_UP) as ctx:
        ctx.traps[FloatOperation] = True
        match context:
            case "series":
                assert_value(getattr(df["x"], op)(), expected, op)
            case "select":
                assert_column(df.select(expr), Float64, [expected] * len(values), op)
            case "group-by":
                assert_column(grouped(df, expr), Float64, [expected], op)
            case "over":
                assert_column(spread(df, expr), Float64, [expected] * len(values), op)
            case "group-local":
                assert_column(grouped(df, getattr(X.shift(0), op)()), Float64, [expected], op)


@pytest.mark.parametrize("op", ["sum", "mean"])
@pytest.mark.parametrize("special", [nan, inf, -inf], ids=["nan", "positive-inf", "negative-inf"])
def test_rolling_total_recovers_after_nonfinite_value_departs(op: str, special: float) -> None:
    df = frame([special, 2.0, 4.0], Float64)
    expr = getattr(X, f"rolling_{op}")(2, 1)
    assert_column(df.select(expr), Float64, [special, special, 6.0 if op == "sum" else 3.0], op)


@pytest.mark.parametrize(
    ("bound", "step"), [(INT64_MAX, 1), (INT64_MIN, -1)], ids=["positive", "negative"]
)
def test_grouped_and_nested_int64_sums(bound: int, step: int) -> None:
    df = DataFrame({"k": [0, 1, 0, 1, 0], "x": [bound, -step, step, step, -step]})
    for expr in (X.sum(), (X + (X.len() - X.len())).sum()):
        assert_column(grouped(df, expr), Int64, [bound, 0], "sum")
        assert_column(spread(df, expr), Int64, [bound, 0, bound, 0, bound], "sum")
        overflow = df.head(4)
        for run in (grouped, spread):
            with pytest.raises(ComputeError, match="^Int64 overflow$"):
                run(overflow, expr)
            assert overflow.equals(DataFrame({"k": [0, 1, 0, 1], "x": [bound, -step, step, step]}))


@pytest.mark.parametrize(
    ("values", "expected"),
    [([2**62, 2**62, -(2**62)], 2**62), ([None, None], 0)],
    ids=["intermediate-overflow", "all-null"],
)
def test_with_columns_sum_broadcasts(values: list[int | None], expected: int) -> None:
    df = frame(values)
    assert_column(df.with_columns(X.sum()), Int64, [expected] * len(values), "sum")


@pytest.mark.parametrize(
    "expr",
    [X.rolling_sum(2), X.cum_sum()],
    ids=["rolling", "cumulative"],
)
def test_emitted_sum_overflow_leaves_input_unchanged(expr: Expr) -> None:
    values = [INT64_MAX, 1, -1]
    df = frame(values)
    with pytest.raises(ComputeError, match="^Int64 overflow$"):
        df.select(expr)
    assert df.equals(frame(values))


@pytest.mark.parametrize(
    ("bound", "step"), [(INT64_MAX, 1), (INT64_MIN, -1)], ids=["positive", "negative"]
)
def test_full_rolling_window_can_hide_an_out_of_range_total(bound: int, step: int) -> None:
    df = frame([bound, step, None, -step])
    assert_column(df.select(X.rolling_sum(3)), Int64, [None] * 4, "sum")


LIFECYCLE_VALUES: list[tuple[DType, list[CellValue]]] = [
    (Int64, [None, 3, -2, None, 6]),
    (Float64, [None, 1.5, -0.0, None, -6.25]),
]


@pytest.mark.parametrize(("dtype", "values"), LIFECYCLE_VALUES, ids=["int64", "float64"])
@pytest.mark.parametrize("op", [r[0] for r in APPLICABILITY])
def test_accumulator_can_finish_repeatedly(
    op: AggregateOp, dtype: DType, values: list[CellValue]
) -> None:
    fresh = reduction_spec(op, dtype).bind(Column(values, dtype))
    state = fresh()
    other = fresh()
    for i in range(len(values) + 1):
        expected = model(values[:i], dtype, op)
        assert_value(state.finish(), expected, op)
        assert_value(state.finish(), expected, op)
        assert_value(other.finish(), model([], dtype, op), op)
        if i < len(values):
            state.add(i)


@pytest.mark.parametrize(("dtype", "values"), LIFECYCLE_VALUES, ids=["int64", "float64"])
@pytest.mark.parametrize("op", ["sum", "mean"])
def test_window_state_counts_added_rows_and_forgets_discarded_ones(
    op: AggregateOp, dtype: DType, values: list[CellValue]
) -> None:
    spec = reduction_spec(op, dtype)
    assert spec.window is not None
    state = spec.window(Column(values, dtype))
    assert not isinstance(state, Extreme)
    for row in range(len(values)):
        state.add(row)
    for start in range(len(values) + 1):
        window = values[start:]
        assert state.count == sum(value is not None for value in window)
        assert_value(state.finish(), model(window, dtype, op), op)
        if start < len(values):
            state.discard(start)
    state.add(1)
    assert state.count == 1
    assert_value(state.finish(), model(values[1:2], dtype, op), op)


@pytest.mark.parametrize("op", [r[0] for r in APPLICABILITY])
def test_every_operation_has_one_registry_entry_with_its_own_name(op: AggregateOp) -> None:
    spec = reduction_spec(op, Int64)
    assert spec.name == op
    assert (spec.window is not None) == (op in ("sum", "mean", "min", "max"))
    if op in ("min", "max"):
        assert spec.window is not None
        first, second = spec.window(Column([1], Int64)), spec.window(Column([1], Int64))
        assert isinstance(first, Extreme)
        assert first is not second
        assert first.maximum == (op == "max")


def grouped_reduction(op: AggregateOp) -> Callable[[Column], object]:
    partition = Partition((0, 0, 1), ((0, 1), (2,)))
    return lambda column: reduce_groups({"r": (op, column)}, partition)


MISMATCHED_STORAGE_RUNS = {
    "series-sum": aggregate.aggregate_sum,
    "series-mean": aggregate.aggregate_mean,
    "series-var": aggregate.aggregate_var,
    "series-max": aggregate.aggregate_max,
    "grouped-sum": grouped_reduction("sum"),
    "grouped-mean": grouped_reduction("mean"),
    "grouped-std": grouped_reduction("std"),
    "grouped-min": grouped_reduction("min"),
    "rolling-sum": lambda column: window.rolling(column, "sum", 2, 1),
    "rolling-max": lambda column: window.rolling(column, "max", 2, 1),
    "cumulative-sum": lambda column: window.cumulative(column, "sum"),
}


@pytest.mark.parametrize("run", MISMATCHED_STORAGE_RUNS.values(), ids=MISMATCHED_STORAGE_RUNS)
@pytest.mark.parametrize(
    ("dtype", "values", "storage"),
    [
        (Float64, [1.5, 2.5, None], array("q", [1, 2, 0])),
        (Int64, [1, 2, None], array("d", [1.0, 2.0, 0.0])),
    ],
    ids=["float64-holding-ints", "int64-holding-floats"],
)
def test_reductions_read_numbers_only_through_checked_storage(
    run: Callable[[Column], object],
    dtype: DType,
    values: list[CellValue],
    storage: array[int] | array[float],
) -> None:
    column = Column(values, dtype)
    column._values = storage
    with pytest.raises(InvariantViolation, match="^incorrect array typecode$"):
        run(column)
