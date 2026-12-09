"""Nullable comparisons over numeric values, Unicode text, and Booleans with False < True."""

import operator
from collections.abc import Callable

from ..bitmap import Bitmap
from ..column import Column
from ..dtype import Boolean, Categorical, CellValue, DType, Int64, String, scalar_dtype
from ..errors import ComputeError, SchemaError

type _Operand = Column | CellValue


def _operand_dtype(operand: _Operand) -> DType:
    if isinstance(operand, Column):
        return operand.dtype
    dtype = scalar_dtype(operand)
    if dtype is None:
        raise TypeError(f"unsupported comparison operand: {type(operand).__name__}")
    if dtype is Int64 and not Int64.accepts(operand):
        raise ComputeError("Int64 overflow")
    return dtype


def comparable(left: DType, right: DType) -> bool:
    """Whether values of two dtypes can be compared without error."""
    return (
        left is right
        or (left.is_numeric and right.is_numeric)
        or {left, right} == {String, Categorical}
    )


def check_comparable(left: DType, right: DType) -> None:
    if not comparable(left, right):
        raise SchemaError(f"cannot compare {left.value} with {right.value}")


def _reader(operand: _Operand) -> Callable[[int], CellValue]:
    if isinstance(operand, Column):
        if operand.dtype.is_numeric:
            return operand.numeric_storage().__getitem__
        return operand.get
    return lambda _: operand


def _compare(
    left: _Operand, right: _Operand, op: Callable[[int | float | str, int | float | str], bool]
) -> Column:
    column = left if isinstance(left, Column) else right
    if not isinstance(column, Column):
        raise TypeError("at least one operand must be a Column")
    length = len(column)
    if left is None or right is None:
        return column.with_storage(Bitmap(length), Bitmap(length), dtype=Boolean)
    a, b = _operand_dtype(left), _operand_dtype(right)
    check_comparable(a, b)

    if isinstance(left, Column) and isinstance(right, Column):
        validity = left.validity & right.validity
    else:
        validity = column.validity.slice(0, length)
    left_at, right_at = _reader(left), _reader(right)

    def compare_at(i: int) -> bool:
        if not validity.get(i):
            return False
        a_value, b_value = left_at(i), right_at(i)
        assert a_value is not None and b_value is not None
        return op(a_value, b_value)

    values = Bitmap.from_bools(compare_at(i) for i in range(length))
    return column.with_storage(values, validity, dtype=Boolean)


def eq(left: _Operand, right: _Operand) -> Column:
    """Compare for equality, propagating nulls."""
    return _compare(left, right, operator.eq)


def ne(left: _Operand, right: _Operand) -> Column:
    """Compare for inequality, propagating nulls."""
    return _compare(left, right, operator.ne)


def lt(left: _Operand, right: _Operand) -> Column:
    """Compare compatible operands using strict less-than."""
    return _compare(left, right, operator.lt)


def le(left: _Operand, right: _Operand) -> Column:
    """Compare compatible operands using less-than-or-equal."""
    return _compare(left, right, operator.le)


def gt(left: _Operand, right: _Operand) -> Column:
    """Compare compatible operands using strict greater-than."""
    return _compare(left, right, operator.gt)


def ge(left: _Operand, right: _Operand) -> Column:
    """Compare compatible operands using greater-than-or-equal."""
    return _compare(left, right, operator.ge)
