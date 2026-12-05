from array import array
from collections.abc import Sequence
from itertools import product
from math import copysign, inf, isfinite, isnan, nan, nextafter

import pyarrow as pa
import pytest
from helpers import number
from hypothesis import example, given
from hypothesis import strategies as st

from miniframe import CellValue
from miniframe.bitmap import Bitmap
from miniframe.column import Column
from miniframe.dtype import (
    INT64_MAX,
    INT64_MIN,
    Boolean,
    Categorical,
    DType,
    Float64,
    Int64,
    String,
)
from miniframe.errors import ComputeError, SchemaError
from miniframe.kernels.cast import cast_column

type Scalar = int | float | bool | str | None

samples: dict[DType, CellValue] = {
    Int64: -2,
    Float64: -2.0,
    Boolean: True,
    String: "-2",
    Categorical: "-2",
}
conversions: dict[tuple[DType, DType], CellValue] = {
    (Boolean, Int64): 1,
    (Int64, Float64): -2.0,
    (Float64, Int64): -2,
    (String, Int64): -2,
    (String, Float64): -2.0,
    (String, Categorical): "-2",
    (Categorical, String): "-2",
}


def buffers(column: Column) -> tuple[bytearray | array, ...]:
    values = column.storage
    validity = column.validity._data
    if isinstance(values, Bitmap):
        return validity, values._data
    if isinstance(values, array):
        return validity, values
    if column.dtype is String:
        text = column.string_storage()
        return validity, text.offsets, text.data
    return validity, column.categorical_storage().codes


def assert_result(column: Column, dtype: DType, expected: Sequence[Scalar]) -> None:
    assert column.dtype is dtype
    assert column.null_count == expected.count(None)
    assert len(column) == len(expected)
    for actual, value in zip(column.to_list(), expected, strict=True):
        if isinstance(value, float) and isnan(value):
            assert isnan(number(actual))
        else:
            assert actual == value
            if isinstance(value, float) and value == 0.0:
                assert copysign(1.0, number(actual)) == copysign(1.0, number(value))


@pytest.mark.parametrize(("source", "target"), list(product(DType, repeat=2)))
def test_conversion_matrix_and_ownership(source: DType, target: DType) -> None:
    cases: list[list[CellValue]] = [[], [None], [None, samples[source]]]
    for values in cases:
        column = Column(values, source)
        storage = buffers(column)
        before = tuple(bytes(buf) for buf in storage)
        if source is target or (source, target) in conversions:
            result = cast_column(column, target)
            expected = [None if v is None else conversions.get((source, target), v) for v in values]
            assert_result(result, target, expected)
            assert result is not column
            assert all(buf is not original for buf in buffers(result) for original in storage)
        else:
            with pytest.raises(
                ComputeError, match=f"^cannot cast {source.value} to {target.value}$"
            ):
                cast_column(column, target)
        assert tuple(bytes(buf) for buf in buffers(column)) == before
        assert_result(column, source, values)


def test_float64_identity_cast_preserves_every_bit() -> None:
    values = [nan, inf, -inf, -0.0, 0.0, None]
    source = Column(values, Float64)
    copy = cast_column(source, Float64)
    assert_result(copy, Float64, values)
    assert bytes(copy.float64_storage()) == bytes(source.float64_storage())


def test_exact_int64_values_round_trip_through_float64() -> None:
    exact = [INT64_MIN, 2**53 - 1, 2**53, 2**53 + 2, INT64_MAX - 1023]
    floats = cast_column(Column(exact, Int64), Float64)
    assert_result(floats, Float64, list(map(float, exact)))
    assert_result(cast_column(floats, Int64), Int64, exact)


def test_negative_zero_casts_to_int64_zero() -> None:
    assert_result(cast_column(Column([-0.0, None], Float64), Int64), Int64, [0, None])


@pytest.mark.parametrize("value", [INT64_MAX, INT64_MIN + 1, 2**53 + 1, -(2**53 + 1)])
def test_integer_precision_loss(value: int) -> None:
    with pytest.raises(
        ComputeError, match="^Int64 to Float64 at position 2: integer loses precision in Float64$"
    ):
        cast_column(Column([0, None, value], Int64), Float64)


@pytest.mark.parametrize(
    "value", [0.5, 1.5, -1.5, nan, inf, -inf, float(2**63), nextafter(float(INT64_MIN), -inf)]
)
def test_invalid_float_to_int(value: float) -> None:
    reason = (
        "outside Int64 range"
        if isfinite(value) and value.is_integer()
        else "expected a finite integral value"
    )
    with pytest.raises(ComputeError, match=f"^Float64 to Int64 at position 1: {reason}$"):
        cast_column(Column([None, value], Float64), Int64)


def test_decimal_grammar_and_limits() -> None:
    integers = [str(INT64_MIN), str(INT64_MAX), "+00012", "-0", "0" * 5000 + "7", None]
    assert_result(
        cast_column(Column(integers, String), Int64), Int64, [INT64_MIN, INT64_MAX, 12, 0, 7, None]
    )
    floats = ["-0", ".5", "1.", "-.5E+2", "0.1", "0e-9999", "5e-324", None]
    assert_result(
        cast_column(Column(floats, String), Float64),
        Float64,
        [-0.0, 0.5, 1.0, -50.0, 0.1, 0.0, 5e-324, None],
    )


@pytest.mark.parametrize("target", [Int64, Float64])
def test_invalid_numeric_text(target: DType) -> None:
    invalid = [
        "",
        " ",
        " 1",
        "1\n",
        "1_0",
        "٥",
        "0xff",
        "+",
        "1e",
        "true",
        "inf",
        "NaN",
        "nan",
        "🍋",
    ]
    if target is Int64:
        grammar_reason = "expected a decimal integer"
        invalid += ["1.0", "2e3"]
        out_of_range = [str(INT64_MAX + 1), str(INT64_MIN - 1), "9" * 5000]
    else:
        grammar_reason = "expected a decimal number"
        out_of_range = ["1e309", "-1e-9999", "1e-400"]
    for reason, examples in (
        (grammar_reason, invalid),
        (f"outside {target.value} range", out_of_range),
    ):
        for value in examples:
            column = Column(["1", None, value], String)
            with pytest.raises(
                ComputeError, match=f"^String to {target.value} at position 2: {reason}$"
            ):
                cast_column(column, target)
            assert_result(column, String, ["1", None, value])


def test_text_dictionary_order_and_utf8() -> None:
    values = [None, "🍋", "", "Київ", "🍋", "", None]
    encoded = cast_column(Column(values, String), Categorical)
    assert_result(encoded, Categorical, values)
    assert encoded.categorical_storage().dictionary == ("🍋", "", "Київ")
    assert list(encoded.categorical_storage().codes) == [0, 0, 1, 2, 0, 1, 0]
    assert_result(cast_column(encoded, String), String, values)
    with pytest.raises(
        ComputeError, match="^String cannot store invalid UTF-8 text at position 0$"
    ):
        cast_column(Column(["\ud800"], Categorical), String)


def test_bad_cast_arguments() -> None:
    with pytest.raises(SchemaError, match="^Unsupported column dtype: 'Float64'$"):
        cast_column(Column([], Int64), "Float64")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="^expected a Column$"):
        cast_column(None, Int64)  # type: ignore[arg-type]


@given(st.lists(st.integers(INT64_MIN, INT64_MAX) | st.none(), max_size=40))
@example(values=[])
def test_int_text_and_exact_float_roundtrip(arrow_ready: None, values: list[int | None]) -> None:
    text = Column((None if v is None else str(v) for v in values), String)
    integers = cast_column(text, Int64)
    assert_result(integers, Int64, values)
    first_inexact = next(
        (i for i, v in enumerate(values) if v is not None and int(float(v)) != v), None
    )
    if first_inexact is not None:
        message = (
            f"^Int64 to Float64 at position {first_inexact}: integer loses precision in Float64$"
        )
        with pytest.raises(ComputeError, match=message):
            cast_column(integers, Float64)
    else:
        floats = cast_column(integers, Float64)
        expected = pa.array(values, type=pa.int64()).cast(pa.float64(), safe=False).to_pylist()
        assert_result(floats, Float64, expected)
        assert_result(cast_column(floats, Int64), Int64, values)


@given(st.lists(st.text() | st.none(), max_size=40))
def test_dictionary_roundtrip(values: list[str | None]) -> None:
    encoded = cast_column(Column(values, String), Categorical)
    assert_result(encoded, Categorical, values)
    assert_result(cast_column(encoded, String), String, values)
    expected = pa.array(values, type=pa.string()).dictionary_encode()
    assert list(encoded.categorical_storage().dictionary) == expected.dictionary.to_pylist()


@given(st.lists(st.floats(allow_nan=False, allow_infinity=False) | st.none(), max_size=40))
def test_float_text_roundtrip_and_integer_cast(values: list[float | None]) -> None:
    strings = Column((None if v is None else repr(v) for v in values), String)
    floats = cast_column(strings, Float64)
    assert_result(floats, Float64, values)
    expected = [None if v is None else int(v) for v in values]
    first_invalid = next(
        (
            (position, v, i)
            for position, (v, i) in enumerate(zip(values, expected, strict=True))
            if v is not None and i is not None and (v != i or not INT64_MIN <= i <= INT64_MAX)
        ),
        None,
    )
    if first_invalid is not None:
        position, value, integer = first_invalid
        reason = "outside Int64 range" if value == integer else "expected a finite integral value"
        with pytest.raises(
            ComputeError, match=f"^Float64 to Int64 at position {position}: {reason}$"
        ):
            cast_column(floats, Int64)
    else:
        assert_result(cast_column(floats, Int64), Int64, expected)
