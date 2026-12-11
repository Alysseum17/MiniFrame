from collections.abc import Iterable, Iterator, Set
from itertools import chain, repeat
from math import isnan
from typing import Final, Self

from .bitmap import Bitmap
from .column import Column
from .dtype import Boolean, CellValue, DType, scalar_dtype
from .errors import SchemaError
from .kernels import aggregate, arithmetic, compare, logic
from .kernels.cast import cast_column
from .ops.sort import argsort

PREVIEW_ROWS: Final = 10


def _infer_column(iterator: Iterator[object]) -> Column:
    for leading_nulls, value in enumerate(iterator):
        if value is None:
            continue
        dtype = scalar_dtype(value)
        if dtype is None:
            raise SchemaError(f"cannot infer dtype from {type(value).__name__}")
        return Column(chain(repeat(None, leading_nulls), (value,), iterator), dtype)
    raise SchemaError("empty or all-null Series requires an explicit dtype")


def build_column(values: Iterable[object], dtype: DType | None) -> Column:
    """Build a column from an ordered iterable of cells, inferring an omitted dtype."""
    if isinstance(values, (Set, str, bytes, bytearray)):
        raise TypeError("expected a sequence")
    if isinstance(values, memoryview) and values.ndim != 1:
        raise TypeError("expected a sequence")
    try:
        iterator = iter(values)
    except TypeError as error:
        raise TypeError("expected a sequence") from error
    return _infer_column(iterator) if dtype is None else Column(iterator, dtype)


def _operand[T](value: Series | T) -> Column | T:
    return value._column if isinstance(value, Series) else value


class Series:
    """A named, immutable column with positional access and nullable elementwise operators.

    Without an explicit dtype, the first non-null built-in int, float, bool, or str
    determines the dtype. All remaining non-null values must have that same type.

    Values may be any ordered iterable, including a one-shot iterator and a one-dimensional
    memoryview. Mappings supply their keys in iteration order. Set-like collections, str, bytes,
    bytearray, memoryviews of any other dimension, and non-iterable scalars raise TypeError.
    Cells are never converted, so third-party scalars such as numpy.int64 raise SchemaError.

    The name must be a built-in str, so that every Series name is a valid column name.
    """

    __slots__ = ("_name", "_column")

    def __init__(self, name: str, values: Iterable[object], dtype: DType | None = None) -> None:
        if type(name) is not str:
            if issubclass(type(name), str):
                raise SchemaError("Series name must be a built-in str")
            raise SchemaError("Series name must be a string")
        self._column = build_column(values, dtype)
        self._name = name

    @classmethod
    def _from_column(cls, name: str, column: Column) -> Self:
        result = cls.__new__(cls)
        result._name = name
        result._column = column
        return result

    def _with_column(self, column: Column) -> Self:
        return self._from_column(self.name, column)

    def unique(self) -> Self:
        """Keep distinct values in order of first occurrence."""
        indices = aggregate.distinct_indices((self._column,), len(self))
        return self._with_column(self._column.take(indices))

    @property
    def name(self) -> str:
        return self._name

    @property
    def dtype(self) -> DType:
        return self._column.dtype

    @property
    def physical_column(self) -> Column:
        """The backing Column itself, for advanced inspection of the physical layout.

        No copy is made and the attribute cannot be reassigned, but this is not deep
        immutability: the Column's buffers are internal and mutable. Mutating them is
        unsupported and may break invariants. Public operations never mutate a Column.
        """
        return self._column

    @property
    def null_count(self) -> int:
        return self._column.null_count

    def __len__(self) -> int:
        return len(self._column)

    def __repr__(self) -> str:
        """Debugging aid showing name, dtype, length and at most ten leading values."""
        shown = min(len(self), PREVIEW_ROWS)
        values = [repr(self._column.get(i)) for i in range(shown)]
        if len(self) > shown:
            values.append("...")
        return (
            f"Series(name={self._name!r}, dtype={self.dtype.value}, length={len(self)}, "
            f"values=[{', '.join(values)}])"
        )

    def __getitem__(self, index: int) -> CellValue:
        """Read a zero-based position given as a built-in integer."""
        return self._column.get(index)

    def to_list(self) -> list[CellValue]:
        """Return an independent list of logical values, including None for nulls."""
        return self._column.to_list()

    def slice(self, offset: int, length: int) -> Self:
        """Copy a range wholly inside the Series. An empty range may start at the end."""
        return self._with_column(self._column.slice(offset, length))

    def cast(self, dtype: DType) -> Self:
        """Copy into the target dtype using strict conversions."""
        return self._with_column(cast_column(self._column, dtype))

    def sort(self, *, descending: bool = False, nulls_last: bool = False) -> Self:
        """Return a stable sorted copy. Nulls come first by default in either direction."""
        if type(descending) is not bool or type(nulls_last) is not bool:
            raise TypeError("descending and nulls_last must be bools")
        permutation = argsort((self._column,), descending=descending, nulls_last=nulls_last)
        return self._with_column(self._column.take(permutation))

    def is_null(self) -> Self:
        """Return a fully valid Boolean Series marking null positions."""
        return self._with_column(self._column.null_mask(is_null=True))

    def is_not_null(self) -> Self:
        """Return a fully valid Boolean Series marking valid positions."""
        return self._with_column(self._column.null_mask(is_null=False))

    def fill_null(self, value: object) -> Self:
        """Replace nulls with a value accepted by the dtype. None leaves values unchanged."""
        return self._with_column(self._column.fill_null(value))

    def equals(self, other: Series, *, null_equal: bool = True) -> bool:
        """Compare name, dtype and logical values. Paired NaNs and signed zeros match.

        Matching nulls compare equal only when null_equal is True.
        """
        if not isinstance(other, Series):
            raise TypeError("other must be a Series")
        if type(null_equal) is not bool:
            raise TypeError("null_equal must be a bool")
        if self.name != other.name or self.dtype is not other.dtype or len(self) != len(other):
            return False
        for i in range(len(self)):
            left, right = self[i], other[i]
            if isinstance(left, float) and isnan(left):
                if not isinstance(right, float) or not isnan(right):
                    return False
            elif left != right or (left is None and not null_equal):
                return False
        return True

    def __bool__(self) -> bool:
        raise TypeError("the truth value of a Series is ambiguous")

    def __add__(self, other: Series | int | float | None) -> Self:
        return self._with_column(arithmetic.add(self._column, _operand(other)))

    def __radd__(self, other: int | float | None) -> Self:
        return self._with_column(arithmetic.add(other, self._column))

    def __sub__(self, other: Series | int | float | None) -> Self:
        return self._with_column(arithmetic.subtract(self._column, _operand(other)))

    def __rsub__(self, other: int | float | None) -> Self:
        return self._with_column(arithmetic.subtract(other, self._column))

    def __mul__(self, other: Series | int | float | None) -> Self:
        return self._with_column(arithmetic.multiply(self._column, _operand(other)))

    def __rmul__(self, other: int | float | None) -> Self:
        return self._with_column(arithmetic.multiply(other, self._column))

    def __truediv__(self, other: Series | int | float | None) -> Self:
        return self._with_column(arithmetic.divide(self._column, _operand(other)))

    def __rtruediv__(self, other: int | float | None) -> Self:
        return self._with_column(arithmetic.divide(other, self._column))

    def __neg__(self) -> Self:
        return self._with_column(arithmetic.negate(self._column))

    def __eq__(self, other: Series | CellValue) -> Self:  # type: ignore[override]
        return self._with_column(compare.eq(self._column, _operand(other)))

    def __ne__(self, other: Series | CellValue) -> Self:  # type: ignore[override]
        return self._with_column(compare.ne(self._column, _operand(other)))

    def __lt__(self, other: Series | CellValue) -> Self:
        return self._with_column(compare.lt(self._column, _operand(other)))

    def __le__(self, other: Series | CellValue) -> Self:
        return self._with_column(compare.le(self._column, _operand(other)))

    def __gt__(self, other: Series | CellValue) -> Self:
        return self._with_column(compare.gt(self._column, _operand(other)))

    def __ge__(self, other: Series | CellValue) -> Self:
        return self._with_column(compare.ge(self._column, _operand(other)))

    def _boolean_operand(self, other: Series | bool | None) -> Column:
        if isinstance(other, Series):
            return other._column
        if other is not None and type(other) is not bool:
            dtype = scalar_dtype(other)
            if dtype is None:
                raise TypeError("expected a Boolean Series, bool or None")
            logic.require_boolean_dtype(dtype)
        return self._column.with_storage(
            Bitmap(len(self), other is True), Bitmap(len(self), other is not None), dtype=Boolean
        )

    def __and__(self, other: Series | bool | None) -> Self:
        return self._with_column(logic.and_kleene(self._column, self._boolean_operand(other)))

    __rand__ = __and__

    def __or__(self, other: Series | bool | None) -> Self:
        return self._with_column(logic.or_kleene(self._column, self._boolean_operand(other)))

    __ror__ = __or__

    def __invert__(self) -> Self:
        return self._with_column(logic.not_kleene(self._column))

    def sum(self) -> int | float:
        """Sum valid numeric values, checking the final exact Int64 total for overflow."""
        return aggregate.aggregate_sum(self._column)

    def mean(self) -> float | None:
        """Return the mean of the valid numeric values, or None for an empty sample."""
        return aggregate.aggregate_mean(self._column)

    def min(self) -> CellValue:
        """Return the least valid value, preserving the first tie."""
        return aggregate.aggregate_min(self._column)

    def max(self) -> CellValue:
        """Return the greatest valid value, preserving the first tie."""
        return aggregate.aggregate_max(self._column)

    def count(self) -> int:
        """Count non-null positions."""
        return aggregate.aggregate_count(self._column)

    def len(self) -> int:
        """Count all positions, including nulls."""
        return aggregate.aggregate_len(self._column)

    def n_unique(self) -> int:
        """Count distinct values, counting null and NaN once each when present."""
        return aggregate.aggregate_n_unique(self._column)

    def var(self) -> float | None:
        """Return sample variance, or None for fewer than two valid observations."""
        return aggregate.aggregate_var(self._column)

    def std(self) -> float | None:
        """Return sample standard deviation, or None for fewer than two valid observations."""
        return aggregate.aggregate_std(self._column)

    def first(self) -> CellValue:
        """Return the first value by position, or None for an empty Series."""
        return aggregate.aggregate_first(self._column)

    def last(self) -> CellValue:
        """Return the last value by position, or None for an empty Series."""
        return aggregate.aggregate_last(self._column)
