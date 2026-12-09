"""Nullable arithmetic promotes mixed operands to Float64. Division always returns Float64."""

import operator
from array import array
from collections.abc import Callable, Iterable
from itertools import repeat
from math import copysign, inf, isnan, nan
from typing import cast

from ..bitmap import Bitmap
from ..column import Column
from ..dtype import INT64_MAX, INT64_MIN, Boolean, CellValue, DType, Float64, Int64, scalar_dtype
from ..errors import ComputeError, SchemaError

type _Number = int | float
type _Operand = Column | CellValue
type _Operation = Callable[[_Number, _Number], _Number]


def checked_int64(value: int) -> int:
    if not INT64_MIN <= value <= INT64_MAX:
        raise ComputeError("Int64 overflow")
    return value


def require_numeric_dtype(dtype: DType, *, raw_scalar: bool = False) -> None:
    if dtype.is_numeric:
        return
    if raw_scalar:
        name = "bool" if dtype is Boolean else "str"
        raise SchemaError(f"expected a numeric operand, got {name}")
    raise SchemaError(f"expected numeric dtype, got {dtype.value}")


def result_dtype(left: DType | None, right: DType | None, *, divide: bool) -> DType:
    return Float64 if divide or Float64 in (left, right) else Int64


def _numeric_dtype(operand: _Operand) -> DType | None:
    if isinstance(operand, Column):
        require_numeric_dtype(operand.dtype)
        return operand.dtype
    if type(operand) is int:
        checked_int64(operand)
        return Int64
    if type(operand) is float:
        return Float64
    if operand is None:
        return None
    if (dtype := scalar_dtype(operand)) is not None:
        require_numeric_dtype(dtype, raw_scalar=True)
    raise TypeError(f"expected a numeric Column, int, float or None, got {type(operand).__name__}")


def _values(operand: Column | int | float | bool | str, length: int) -> Iterable[_Number]:
    if isinstance(operand, Column):
        return operand.numeric_storage()
    return repeat(cast(_Number, operand), length)


def _divide(left: _Number, right: _Number) -> float:
    numerator, divisor = float(left), float(right)
    if divisor != 0.0:
        return numerator / divisor
    if numerator == 0.0 or isnan(numerator):
        return nan
    return copysign(inf, numerator) * copysign(1.0, divisor)


def _binary(left: _Operand, right: _Operand, operation: _Operation) -> Column:
    column = left if isinstance(left, Column) else right
    if not isinstance(column, Column):
        raise TypeError("at least one operand must be a Column")
    left_dtype, right_dtype = _numeric_dtype(left), _numeric_dtype(right)
    dtype = result_dtype(left_dtype, right_dtype, divide=operation is _divide)
    length = len(column)
    typecode = "q" if dtype is Int64 else "d"
    if left is None or right is None:
        return column.with_storage(array(typecode, [0]) * length, Bitmap(length), dtype=dtype)

    if isinstance(left, Column) and isinstance(right, Column):
        validity = left.validity & right.validity
    else:
        validity = column.validity.slice(0, length)
    pairs = zip(_values(left, length), _values(right, length), strict=True)
    results = (operation(a, b) if validity.get(i) else 0 for i, (a, b) in enumerate(pairs))
    values = (
        array("q", (checked_int64(cast(int, v)) for v in results))
        if dtype is Int64
        else array("d", results)
    )
    return column.with_storage(values, validity, dtype=dtype)


def add(left: _Operand, right: _Operand) -> Column:
    """Add numeric operands, propagating nulls and checking Int64 overflow."""
    return _binary(left, right, operator.add)


def subtract(left: _Operand, right: _Operand) -> Column:
    """Subtract the right operand from the left, propagating nulls."""
    return _binary(left, right, operator.sub)


def multiply(left: _Operand, right: _Operand) -> Column:
    """Multiply numeric operands, propagating nulls and checking Int64 overflow."""
    return _binary(left, right, operator.mul)


def divide(left: _Operand, right: _Operand) -> Column:
    """Return the Float64 quotient with IEEE signed-zero and infinity semantics."""
    return _binary(left, right, _divide)


def negate(column: Column) -> Column:
    """Negate known values, preserving dtype and checking Int64 overflow."""
    if not isinstance(column, Column):
        raise TypeError("expected a Column")
    dtype = _numeric_dtype(column)
    validity = column.validity.slice(0, len(column))
    values: array[int] | array[float]
    if dtype is Int64:
        values = array("q", (checked_int64(-v) for v in column.int64_storage()))
    else:
        values = array(
            "d", (-v if validity.get(i) else 0.0 for i, v in enumerate(column.float64_storage()))
        )
    return column.with_storage(values, validity)
