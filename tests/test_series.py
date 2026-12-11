import operator
from collections.abc import Callable, Iterator, Sequence
from enum import StrEnum
from math import inf, nan
from typing import Any, cast

import pytest
from helpers import assert_separate_buffers, column_of
from hypothesis import given
from hypothesis import strategies as st
from strategies import frame_snapshot, physical_snapshot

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
    SchemaError,
    Series,
    ShapeError,
    String,
    col,
)
from miniframe.column import Column
from miniframe.dtype import INT64_MAX, INT64_MIN

type Scalar = int | float | bool | str | None
COMPARISONS = (operator.eq, operator.ne, operator.lt, operator.le, operator.gt, operator.ge)
SAMPLES = [(Int64, 2), (Float64, -0.0), (Boolean, False), (String, "Київ"), (Categorical, "🙂")]


def assert_series(
    series: Series, dtype: DType, expected: Sequence[Scalar], name: str = "x"
) -> None:
    assert isinstance(series, Series)
    assert series.name == name
    assert series.dtype is dtype
    assert len(series) == len(expected)
    assert series.null_count == expected.count(None)
    for actual, wanted in zip(series.to_list(), expected, strict=True):
        assert type(actual) is type(wanted)
        if isinstance(wanted, float):
            assert isinstance(actual, float) and actual.hex() == wanted.hex()
        else:
            assert actual == wanted


@pytest.mark.parametrize(("dtype", "value"), SAMPLES)
def test_construction_fill_and_copy(dtype: DType, value: Scalar) -> None:
    for values in ([], [None] * 3, [value, None], [value]):
        source = Series("x", iter(values), dtype)
        assert_series(source, dtype, values)
        for result in (source.slice(0, len(source)), source.cast(dtype), source.fill_null(None)):
            assert_series(result, dtype, values)
            assert_separate_buffers(result, source)
        assert_series(source.fill_null(value), dtype, [value] * len(values))
        assert_series(source, dtype, values)


@pytest.mark.parametrize(("dtype", "value"), SAMPLES[:-1])
def test_inference_from_one_pass_input(dtype: DType, value: Scalar) -> None:
    class Once:
        consumed = False

        def __iter__(self) -> Iterator[Scalar]:
            assert not self.consumed
            self.consumed = True
            yield from (None, None, value, None, value)

    for explicit in (None, dtype):
        assert_series(Series("x", Once(), explicit), dtype, [None, None, value, None, value])


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ([], "empty or all-null Series requires an explicit dtype"),
        ([None, None], "empty or all-null Series requires an explicit dtype"),
        ([object()], "cannot infer dtype from object"),
        ([1, True], "Int64 cannot store bool at position 1"),
        ([False, 0], "Boolean cannot store int at position 1"),
        ([1.0, 1], "Float64 cannot store int at position 1"),
        (["1", 1], "String cannot store int at position 1"),
    ],
)
def test_inference_requires_one_builtin_type(values: list[object], message: str) -> None:
    with pytest.raises(SchemaError, match=f"^{message}$"):
        Series("x", iter(values))


def test_constructor_validation_and_int64_bounds() -> None:
    with pytest.raises(SchemaError, match="^Series name must be a string$"):
        Series(1, [])  # type: ignore[arg-type]
    with pytest.raises(SchemaError, match="^Unsupported column dtype: 'Int64'$"):
        Series("x", [], "Int64")  # type: ignore[arg-type]
    with pytest.raises(SchemaError, match="^Boolean cannot store int at position 0$"):
        Series("x", [1], Boolean)
    assert_series(Series("x", [INT64_MIN, INT64_MAX]), Int64, [INT64_MIN, INT64_MAX])
    for overflow in (INT64_MIN - 1, INT64_MAX + 1):
        with pytest.raises(ComputeError, match="^Int64 overflow at position 1$"):
            Series("x", [None, overflow])


def test_series_owns_input_and_materialized_values() -> None:
    values = [0, None, 12]
    source = Series("x", values)
    values.clear()
    source.to_list().clear()
    assert [source[i] for i in range(len(source))] == [0, None, 12]


def test_invalid_positions_on_nullable_series() -> None:
    source = Series("x", [0, None, 12])
    for index in (-1, 3):
        with pytest.raises(IndexError, match=f"^row {index} out of range for length 3$"):
            source[index]
    for invalid in (True, 0.0, "0", slice(1, 2)):
        with pytest.raises(TypeError, match="^column index must be an int$"):
            source[invalid]  # type: ignore[index]


@pytest.mark.parametrize("field", ["name", "dtype", "null_count"])
def test_series_metadata_is_read_only(field: str) -> None:
    with pytest.raises(AttributeError):
        setattr(Series("x", [0, None, 12]), field, None)


def test_series_item_assignment_is_rejected() -> None:
    source = Series("x", [0, None, 12])
    with pytest.raises(TypeError, match="^'Series' object does not support item assignment$"):
        source[1] = 0  # type: ignore[index]
    assert source.to_list() == [0, None, 12]


def test_physical_column_is_the_backing_column_without_a_copy() -> None:
    source = Series("x", ["a", None, "猫"])
    column = source.physical_column
    assert type(column) is Column
    assert source.physical_column is column
    assert column.string_storage() is source.physical_column.string_storage()
    assert (column.dtype, len(column), column.null_count) == (String, 3, 1)
    assert column.validity.to_bytes() == b"\x05"
    assert column.string_storage().offsets.tolist() == [0, 1, 1, 4]
    assert bytes(column.string_storage().data) == "a猫".encode()
    frame = DataFrame.from_series([source])
    assert frame["x"].physical_column is column


def test_physical_column_cannot_be_reassigned_or_deleted() -> None:
    source = Series("x", [0, None, 12])
    column = source.physical_column
    with pytest.raises(
        AttributeError, match="^property 'physical_column' of 'Series' object has no setter$"
    ):
        source.physical_column = Column([1], Int64)  # type: ignore[misc]
    with pytest.raises(
        AttributeError, match="^property 'physical_column' of 'Series' object has no deleter$"
    ):
        del source.physical_column
    assert source.physical_column is column
    assert source.to_list() == [0, None, 12]


def test_physical_column_is_not_deep_immutability() -> None:
    source = Series("x", [0, None, 12])
    frame = DataFrame.from_series([source])
    before = frame_snapshot(frame)
    source.physical_column.int64_storage()[1] = 7
    after = frame_snapshot(frame)
    assert source.to_list() == [0, None, 12]
    assert after[:3] == before[:3]
    assert after[3] != before[3]


def test_public_transformations_leave_the_physical_column_unchanged() -> None:
    source = Series("x", [3, None, 1])
    before = physical_snapshot(source.physical_column)
    results = [
        source.fill_null(0),
        source.sort(),
        source.slice(0, 2),
        source.cast(Float64),
        source.is_null(),
        source + 1,
    ]
    assert all(result.physical_column is not source.physical_column for result in results)
    assert physical_snapshot(source.physical_column) == before


def test_invalid_slices_on_nullable_series() -> None:
    source = Series("x", [0, None, 12])
    with pytest.raises(IndexError, match=r"^slice \[1, 4\) out of range for length 3$"):
        source.slice(1, 3)
    with pytest.raises(TypeError, match="^slice offset and length must be ints$"):
        source.slice(False, 1)


@pytest.mark.parametrize("op", (operator.add, operator.sub, operator.mul, operator.truediv))
def test_arithmetic_operands(op: Callable) -> None:
    source = Series("x", [6, None, 4])
    right = Series("y", [2.5, 8.0, None])
    assert_series(op(source, right), Float64, [op(6, 2.5), None, None])
    for a, b, expected in (
        (source, 2, [op(6, 2), None, op(4, 2)]),
        (2, source, [op(2, 6), None, op(2, 4)]),
        (None, source, [None] * 3),
        (source, None, [None] * 3),
    ):
        result = op(a, b)
        assert_series(result, Float64 if op is operator.truediv else Int64, expected)
        assert_separate_buffers(result, source)
    assert_series(source, Int64, [6, None, 4])
    assert_series(right, Float64, [2.5, 8.0, None], "y")


def test_numeric_edge_cases() -> None:
    assert_series(-Series("x", [3, None, -1]), Int64, [-3, None, 1])
    assert_series(Series("x", [-3, 0, 2, None]) / -0.0, Float64, [inf, nan, -inf, None])
    with pytest.raises(ComputeError, match="^Int64 overflow$"):
        -Series("x", [INT64_MIN])
    with pytest.raises(ComputeError, match="^Int64 overflow$"):
        Series("x", [INT64_MAX]) + 1
    with pytest.raises(SchemaError, match="^expected a numeric operand, got bool$"):
        Series("x", [1]) * False
    with pytest.raises(SchemaError, match="^expected numeric dtype, got String$"):
        Series("x", ["2"]) / 2


@pytest.mark.parametrize("op", COMPARISONS)
def test_comparisons_preserve_precision_nan_and_operand_order(op: Callable) -> None:
    integers = [2**53 + 1, 5, None, 3]
    floats = [float(2**53), nan, -0.0, None]
    source = Series("x", integers)
    expected = [op(integers[0], floats[0]), op(5, nan), None, None]
    for other in (Series("y", floats), Column(floats, Float64)):
        assert_series(op(source, other), Boolean, expected)
    assert_series(
        op(Column(floats, Float64), source),
        Boolean,
        [op(floats[0], integers[0]), op(nan, 5), None, None],
    )
    for scalar in (2.5, None):
        assert_series(
            op(source, scalar),
            Boolean,
            [None if x is None or scalar is None else op(x, scalar) for x in integers],
        )
        assert_series(
            op(scalar, source),
            Boolean,
            [None if x is None or scalar is None else op(scalar, x) for x in integers],
        )


def test_categorical_comparisons_use_logical_text() -> None:
    left = Series("x", ["я", "a", None], Categorical)
    for dtype in (String, Categorical):
        right = Series("y", ["a", "я", None], dtype)
        assert_series(left > right, Boolean, [True, False, None])
        assert_series(left == right, Boolean, [False, False, None])
    assert_series(cast(Series, "я" == left), Boolean, [True, False, None])
    with pytest.raises(SchemaError, match="^cannot compare Categorical with Int64$"):
        operator.eq(left, 0)


@pytest.mark.parametrize(
    ("dtype", "op"), [(Int64, operator.sub), (String, operator.eq), (Boolean, operator.or_)]
)
def test_mismatched_lengths(dtype: DType, op: Callable) -> None:
    with pytest.raises(ShapeError, match="^bitmap lengths differ: 1 and 0$"):
        op(Series("x", [None], dtype), Series("y", [], dtype))


@pytest.mark.parametrize(
    ("scalar", "conjunction", "disjunction"),
    [
        (True, [True, False, None], [True, True, True]),
        (False, [False, False, False], [True, False, None]),
        (None, [None, False, None], [True, None, None]),
    ],
)
def test_kleene_truth_table(
    scalar: bool | None, conjunction: list[Scalar], disjunction: list[Scalar]
) -> None:
    source = Series("x", [True, False, None])
    right = Series("y", [scalar] * 3, Boolean)
    for result in (source & right, source & scalar, scalar & source):
        assert_series(result, Boolean, conjunction)
    for result in (source | right, source | scalar, scalar | source):
        assert_series(result, Boolean, disjunction)
    assert_series(~source, Boolean, [False, True, None])
    assert_series(source, Boolean, [True, False, None])


@pytest.mark.parametrize("values", [[], [None] * 9])
def test_boolean_empty_and_all_null(values: list[Scalar]) -> None:
    source = Series("x", values, Boolean)
    assert_series(~source, Boolean, values)
    assert_series(source | True, Boolean, [True] * len(values))
    assert_series(False & source, Boolean, [False] * len(values))
    for invalid in (0, 1):
        with pytest.raises(SchemaError, match="^expected Boolean dtype, got Int64$"):
            operator.and_(source, invalid)
    with pytest.raises(SchemaError, match="^expected Boolean dtype, got Int64$"):
        operator.or_(source, Series("y", values, Int64))


def test_cast_and_packed_null_masks() -> None:
    source = Series("x", [None, "5", None, "", "🙂", None, None, "", None, "9"])
    assert_series(source.cast(Categorical), Categorical, source.to_list())
    assert_series(source.slice(0, 2).cast(Int64) + 2, Int64, [None, 7])
    with pytest.raises(
        ComputeError, match="^String to Int64 at position 3: expected a decimal integer$"
    ):
        source.cast(Int64)
    with pytest.raises(ComputeError, match="^cannot cast String to Boolean$"):
        source.cast(Boolean)
    with pytest.raises(SchemaError, match="^Unsupported column dtype: 'String'$"):
        source.cast("String")  # type: ignore[arg-type]
    for mask, packed in ((source.is_null(), b"\x65\x01"), (source.is_not_null(), b"\x9a\x02")):
        assert column_of(mask).boolean_storage().to_bytes() == packed
        assert column_of(mask).validity.to_bytes() == b"\xff\x03"
        assert column_of(mask).boolean_storage()._data is not column_of(source).validity._data
        assert column_of(mask).validity._data is not column_of(source).validity._data


@pytest.mark.parametrize(
    ("dtype", "bad"), [(Int64, True), (Float64, 1), (Boolean, 0), (String, b"a"), (Categorical, 4)]
)
def test_invalid_fill_even_without_nulls(dtype: DType, bad: object) -> None:
    for values in ([], [None]):
        with pytest.raises(
            SchemaError, match=f"^{dtype.value} cannot store {type(bad).__name__} at position 0$"
        ):
            Series("x", values, dtype).fill_null(bad)


def test_fill_validates_unused_replacement() -> None:
    with pytest.raises(ComputeError, match="^Int64 overflow at position 0$"):
        Series("x", [1]).fill_null(2**63)
    with pytest.raises(SchemaError, match="^String cannot store invalid UTF-8 text at position 0$"):
        Series("x", ["valid"]).fill_null("\ud800")


EQUALS_LEFT = Series("x", [nan, None, -0.0])
EQUALS_RIGHT = Series("x", [float("nan"), None, 0.0])


def test_equals_contract() -> None:
    left, right = EQUALS_LEFT, EQUALS_RIGHT
    assert left.equals(right) is True
    assert left.equals(right, null_equal=False) is False
    assert left.slice(0, 1).equals(right.slice(0, 1), null_equal=False) is True
    for other in (
        Series("y", right.to_list()),
        Series("x", [], Float64),
        Series("x", [0, None, 0]),
        Series("x", [nan, 1.0, 0.0]),
        Series("x", [nan, None, 1.0]),
        Series("x", [0.0, None, 0.0]),
    ):
        assert left.equals(other) is False
        assert other.equals(left) is False
    with pytest.raises(TypeError, match="^other must be a Series$"):
        left.equals([nan, None, 0.0])  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="^null_equal must be a bool$"):
        left.equals(right, null_equal=1)  # type: ignore[arg-type]


def test_elementwise_operations_treat_nan_as_a_value_and_null_as_missing() -> None:
    left, right = EQUALS_LEFT, EQUALS_RIGHT
    assert_series(left == right, Boolean, [False, None, True])
    assert_series(left.is_null(), Boolean, [False, True, False])
    assert_series(left.fill_null(4.5), Float64, [nan, 4.5, -0.0])


def test_series_is_neither_truthy_nor_hashable() -> None:
    with pytest.raises(TypeError, match="^the truth value of a Series is ambiguous$"):
        bool(EQUALS_LEFT == EQUALS_RIGHT)
    with pytest.raises(TypeError, match="^unhashable type: 'Series'$"):
        hash(EQUALS_LEFT)


def test_equals_without_null_equality_accepts_matching_valid_values() -> None:
    assert Series("x", [1, 2]).equals(Series("x", [1, 2]), null_equal=False) is True


def test_equals_without_null_equality_rejects_matching_nulls() -> None:
    nulls = Series("x", [None], Int64)
    assert nulls.equals(Series("x", [None], Int64), null_equal=False) is False


@pytest.mark.parametrize(
    ("left", "right", "with_nulls", "without_nulls"),
    [
        pytest.param([1, 2], [1, 3], False, False, id="unequal-valid"),
        pytest.param([None, None], [None, None], True, False, id="null-only"),
        pytest.param([1, None], [1, None], True, False, id="mixed"),
        pytest.param([1, None], [1, 2], False, False, id="one-sided-null"),
        pytest.param([], [], True, True, id="typed-empty"),
    ],
)
def test_equals_null_flag_matrix(
    left: list[CellValue], right: list[CellValue], with_nulls: bool, without_nulls: bool
) -> None:
    a, b = Series("x", left, Int64), Series("x", right, Int64)
    for flag, expected in ((True, with_nulls), (False, without_nulls)):
        assert a.equals(b, null_equal=flag) is expected
        assert b.equals(a, null_equal=flag) is expected


@pytest.mark.parametrize(
    ("dtype", "left", "right", "with_nulls", "without_nulls"),
    [
        pytest.param(Float64, [nan, 1.5], [nan, 1.5], True, True, id="matching-nan"),
        pytest.param(Float64, [nan], [1.0], False, False, id="nan-against-number"),
        pytest.param(Float64, [-0.0, None], [0.0, None], True, False, id="signed-zero"),
        pytest.param(Boolean, [True, False], [True, False], True, True, id="boolean"),
        pytest.param(Boolean, [False, None], [False, None], True, False, id="boolean-null"),
        pytest.param(Boolean, [False, None], [True, None], False, False, id="boolean-unequal"),
        pytest.param(String, ["", "猫"], ["", "猫"], True, True, id="string"),
        pytest.param(String, ["", None], ["", None], True, False, id="string-null"),
        pytest.param(String, [None], [""], False, False, id="null-against-empty-text"),
        pytest.param(Categorical, ["a", "猫"], ["a", "猫"], True, True, id="categorical"),
        pytest.param(Categorical, [None, "a"], [None, "a"], True, False, id="categorical-null"),
    ],
)
def test_equals_null_flag_across_dtypes(
    dtype: DType,
    left: list[CellValue],
    right: list[CellValue],
    with_nulls: bool,
    without_nulls: bool,
) -> None:
    a, b = Series("x", left, dtype), Series("x", right, dtype)
    for flag, expected in ((True, with_nulls), (False, without_nulls)):
        assert a.equals(b, null_equal=flag) is expected
        assert b.equals(a, null_equal=flag) is expected


@pytest.mark.parametrize(
    "other",
    [
        pytest.param(Series("y", [1, 2]), id="name"),
        pytest.param(Series("x", [1.0, 2.0]), id="dtype"),
        pytest.param(Series("x", [1, 2, 2]), id="length"),
    ],
)
@pytest.mark.parametrize("flag", [True, False])
def test_equals_metadata_mismatch_ignores_null_flag(other: Series, flag: bool) -> None:
    series = Series("x", [1, 2])
    assert series.equals(other, null_equal=flag) is False
    assert other.equals(series, null_equal=flag) is False


@pytest.mark.parametrize(
    ("dtype", "scalars"),
    [
        (Int64, st.integers(INT64_MIN, INT64_MAX)),
        (Float64, st.floats()),
        (Boolean, st.booleans()),
        (String, st.text()),
        (Categorical, st.text()),
    ],
)
@given(data=st.data())
def test_nullable_transformations(
    dtype: DType, scalars: st.SearchStrategy, data: st.DataObject
) -> None:
    values = data.draw(st.lists(st.none() | scalars))
    replacement = data.draw(scalars)
    offset = data.draw(st.integers(0, len(values)))
    length = data.draw(st.integers(0, len(values) - offset))
    source = Series("x", iter(values), dtype)
    assert_series(source.slice(offset, length), dtype, values[offset : offset + length])
    assert_series(source.is_null(), Boolean, [v is None for v in values])
    assert_series(source.is_not_null(), Boolean, [v is not None for v in values])
    assert_series(
        source.fill_null(replacement), dtype, [replacement if v is None else v for v in values]
    )
    assert_series(
        source == replacement, Boolean, [None if v is None else v == replacement for v in values]
    )
    if dtype is Boolean:
        expected = [False if v is False or replacement is False else v for v in values]
        assert_series(source & replacement, Boolean, expected)
    assert_series(source, dtype, values)


@given(st.lists(st.tuples(st.none() | st.integers(-1000, 1000), st.none() | st.floats())))
def test_mixed_numeric_series(pairs: list[tuple[int | None, float | None]]) -> None:
    left = Series("x", (x for x, _ in pairs), Int64)
    right = Series("y", (y for _, y in pairs), Float64)
    difference = left - right
    assert_series(
        difference, Float64, [None if x is None or y is None else x - y for x, y in pairs]
    )
    assert_series(
        difference >= 0, Boolean, [None if x is None or y is None else x - y >= 0 for x, y in pairs]
    )
    assert_series(
        left < right, Boolean, [None if x is None or y is None else x < y for x, y in pairs]
    )
    assert_series(left, Int64, [x for x, _ in pairs])
    assert_series(right, Float64, [y for _, y in pairs], "y")


def test_series_scalar_aggregates() -> None:
    source = Series("x", [None, "2", "4", "6", None])
    s = source.cast(Int64) - 1
    for actual, expected in (
        (s.sum(), 9),
        (s.mean(), 3.0),
        (s.min(), 1),
        (s.max(), 5),
        (s.count(), 3),
        (s.len(), 5),
        (s.n_unique(), 4),
        (s.var(), 4.0),
        (s.std(), 2.0),
        (s.first(), None),
        (s.last(), None),
    ):
        assert type(actual) is type(expected)
        assert actual == expected
    assert_series(s, Int64, [None, 1, 3, 5, None])
    assert_series(source, String, [None, "2", "4", "6", None])
    assert type(s.cast(Float64).sum()) is float


def test_boolean_series_supports_ordered_reductions() -> None:
    flags = Series("flags", [False, True, None, True])
    assert flags.first() is False
    assert flags.last() is True
    assert flags.n_unique() == 3
    assert flags.min() is False
    assert flags.max() is True


@pytest.mark.parametrize("method", ["sum", "mean", "var", "std"])
def test_boolean_series_rejects_numeric_reductions(method: str) -> None:
    flags = Series("flags", [False, True, None, True])
    with pytest.raises(SchemaError, match=f"^{method} requires a numeric operand, got Boolean$"):
        getattr(flags, method)()


def test_categorical_series_orders_by_value_and_has_no_mean() -> None:
    text = Series("text", ["last", "first"], Categorical)
    assert (text.min(), text.max()) == ("first", "last")
    with pytest.raises(SchemaError, match="^mean requires a numeric operand, got Categorical$"):
        text.mean()


def test_series_sum_reports_int64_overflow() -> None:
    with pytest.raises(ComputeError, match="^Int64 overflow$"):
        Series("x", [INT64_MAX, 1]).sum()


@pytest.mark.parametrize(
    ("dtype", "low", "high"),
    [
        (Int64, -2, 1),
        (Float64, -inf, nan),
        (Boolean, False, True),
        (String, "", "🙂"),
        (Categorical, "a", "z"),
    ],
)
def test_series_sort_owns_result(dtype: DType, low: Scalar, high: Scalar) -> None:
    values = [high, None, low, high]
    source = Series("key", values, dtype)
    for result, expected in (
        (source.sort(), [None, low, high, high]),
        (source.sort(descending=True, nulls_last=True), [high, high, low, None]),
    ):
        assert_series(result, dtype, expected, "key")
        assert_separate_buffers(result, source)
    assert_series(source, dtype, values, "key")


@pytest.mark.parametrize(
    "options",
    [{"descending": [True]}, {"nulls_last": (False,)}, {"descending": 1}, {"nulls_last": None}],
)
def test_series_sort_requires_boolean_flags(options: dict[str, object]) -> None:
    with pytest.raises(TypeError, match="^descending and nulls_last must be bools$"):
        Series("key", [], Int64).sort(**options)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("operation", "dtype", "invalid", "reason"),
    [
        pytest.param(operator.add, Int64, "x", "expected a numeric operand, got str", id="add"),
        pytest.param(
            operator.sub, Int64, True, "expected a numeric operand, got bool", id="subtract"
        ),
        pytest.param(
            operator.mul, Int64, "x", "expected a numeric operand, got str", id="multiply"
        ),
        pytest.param(
            operator.truediv, Int64, False, "expected a numeric operand, got bool", id="divide"
        ),
        pytest.param(operator.eq, Int64, "x", "cannot compare Int64 with String", id="equal"),
        pytest.param(operator.lt, Int64, True, "cannot compare Int64 with Boolean", id="order"),
        pytest.param(operator.and_, Boolean, 1, "expected Boolean dtype, got Int64", id="and"),
        pytest.param(operator.or_, Boolean, "x", "expected Boolean dtype, got String", id="or"),
    ],
)
@pytest.mark.parametrize("reflected", [False, True], ids=["forward", "reflected"])
def test_operand_schema_errors_match_eager_and_expression(
    operation: Callable[[Series | Expr | CellValue, Series | Expr | CellValue], Series | Expr],
    dtype: DType,
    invalid: CellValue,
    reason: str,
    reflected: bool,
) -> None:
    frame = DataFrame({"x": [None]}, schema={"x": dtype})
    series = frame["x"]
    expression = col("x")
    with pytest.raises(SchemaError, match=f"^{reason}$"):
        operation(invalid, series) if reflected else operation(series, invalid)
    result = operation(invalid, expression) if reflected else operation(expression, invalid)
    assert isinstance(result, Expr)
    with pytest.raises(SchemaError, match=f"^{reason}$"):
        frame.select(result)


@pytest.mark.parametrize(
    ("operation", "message"),
    [
        pytest.param(
            operator.add, "expected a numeric Column, int, float or None, got object", id="add"
        ),
        pytest.param(operator.lt, "unsupported comparison operand: object", id="lt"),
        pytest.param(operator.and_, "expected a Boolean Series, bool or None", id="and"),
    ],
)
def test_arbitrary_objects_are_invalid_operand_arguments(
    operation: Callable[[Series | Expr, object], Series | Expr],
    message: str,
) -> None:
    series = Series("x", [True]) if operation is operator.and_ else Series("x", [1])
    with pytest.raises(TypeError, match=f"^{message}$"):
        operation(series, object())
    with pytest.raises(TypeError, match="^unsupported scalar type: object$"):
        operation(col("x"), object())


@pytest.mark.parametrize(("dtype", "value"), SAMPLES, ids=[d.value for d, _ in SAMPLES])
def test_public_position_errors_on_dense_series(dtype: DType, value: CellValue) -> None:
    series = Series("x", [value], dtype)
    for index in (-1, 1):
        with pytest.raises(IndexError, match=f"^row {index} out of range for length 1$"):
            series[index]
    with pytest.raises(IndexError) as failure:
        series.slice(1, 1)
    assert str(failure.value) == "slice [1, 2) out of range for length 1"
    assert series.slice(1, 0).to_list() == []


@pytest.mark.parametrize(
    ("series", "expected"),
    [
        (Series("x", [], Int64), "Series(name='x', dtype=Int64, length=0, values=[])"),
        (
            Series("f", [-0.0, nan, inf, None, 0.0]),
            "Series(name='f', dtype=Float64, length=5, values=[-0.0, nan, inf, None, 0.0])",
        ),
        (
            Series("it's", ["a'b", None, "é"], Categorical),
            "Series(name=\"it's\", dtype=Categorical, length=3, values=[\"a'b\", None, 'é'])",
        ),
        (
            Series("n", range(12)),
            "Series(name='n', dtype=Int64, length=12, values=[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, ...])",
        ),
        (
            Series("b", [None, True], Boolean),
            "Series(name='b', dtype=Boolean, length=2, values=[None, True])",
        ),
    ],
)
def test_repr_is_a_bounded_preview(series: Series, expected: str) -> None:
    assert repr(series) == expected
    assert repr(series) == expected


def test_repr_reads_only_preview_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    series = Series("v", range(10_000))
    read: list[int] = []
    get = Column.get

    def counted(column: Column, index: int) -> CellValue:
        read.append(index)
        return get(column, index)

    monkeypatch.setattr(Column, "get", counted)
    assert repr(series).endswith("values=[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, ...])")
    assert read == list(range(10))


class SeriesLabel(StrEnum):
    A = "a"


class TextLabel(str):
    pass


class HookedLabel(str):
    def __eq__(self, other: object) -> bool:
        raise AssertionError("label equality must not be used")

    def __hash__(self) -> int:
        raise AssertionError("label hashing must not be used")


class UnhashableLabel(str):
    __hash__: Any = None


STRING_SUBCLASSES = [
    pytest.param(SeriesLabel.A, id="str-enum"),
    pytest.param(TextLabel("a"), id="subclass"),
    pytest.param(HookedLabel("a"), id="hooked-subclass"),
    pytest.param(UnhashableLabel("a"), id="unhashable-subclass"),
]


@pytest.mark.parametrize("name", ["", "a", "猫 🙂", " "])
def test_series_names_are_built_in_strings(name: str) -> None:
    series = Series(name, [1])
    assert type(series.name) is str and series.name == name


@pytest.mark.parametrize("name", STRING_SUBCLASSES)
def test_series_names_reject_string_subclasses(name: str) -> None:
    with pytest.raises(SchemaError) as failure:
        Series(name, [1])
    assert type(failure.value) is SchemaError
    assert str(failure.value) == "Series name must be a built-in str"


@pytest.mark.parametrize("name", [1, None, b"a", ["a"], 1.5])
def test_series_names_that_are_not_strings_keep_their_message(name: object) -> None:
    with pytest.raises(SchemaError, match="^Series name must be a string$"):
        Series(cast(str, name), [1])


@pytest.mark.parametrize("cell", STRING_SUBCLASSES)
@pytest.mark.parametrize("dtype", [String, Categorical])
def test_text_cells_must_be_built_in_strings(cell: str, dtype: DType) -> None:
    kind = type(cell).__name__
    with pytest.raises(SchemaError, match=f"^cannot infer dtype from {kind}$"):
        Series("x", [None, cell])
    with pytest.raises(SchemaError, match=f"^{dtype.value} cannot store {kind} at position 1$"):
        Series("x", ["a", cell], dtype)
    with pytest.raises(SchemaError, match=f"^{dtype.value} cannot store {kind} at position 0$"):
        DataFrame({"a": [cell]}, schema={"a": dtype})
