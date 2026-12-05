from array import array
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import chain, pairwise
from math import copysign
from sys import byteorder
from typing import Literal, Self, cast, overload

from .bitmap import Bitmap, packed_size
from .dtype import (
    INDEX_TYPECODE,
    Boolean,
    Categorical,
    CellValue,
    DType,
    Float64,
    Int64,
    String,
)
from .errors import ComputeError, SchemaError

_INT32_MAX = 2**31 - 1


class InvariantViolation(Exception):
    """Physical column storage violates its representation contract."""


DEBUG_INVARIANTS = False


def _require_invariant(condition: bool, message: str) -> None:
    if not condition:
        raise InvariantViolation(message)


if byteorder != "little":
    raise RuntimeError("MiniFrame requires little-endian byte order")
for _code, _size in ((INDEX_TYPECODE, 4), ("q", 8), ("d", 8)):
    if array(_code).itemsize != _size:
        raise RuntimeError(f"MiniFrame requires {_size * 8}-bit array({_code!r}) elements")


@dataclass(slots=True)
class _StringStorage:
    """UTF-8 bytes of every row, delimited by signed 32-bit byte offsets.

    A column of n rows has n + 1 offsets. The first offset is 0, offsets never
    decrease, and the last equals len(data). Row i occupies
    data[offsets[i]:offsets[i + 1]], which is empty for a null row and valid
    UTF-8 for a valid row.
    """

    offsets: array[int]
    data: bytearray

    @classmethod
    def from_chunks(cls, chunks: Iterable[bytes | memoryview]) -> Self:
        offsets = array(INDEX_TYPECODE, [0])
        data = bytearray()
        for chunk in chunks:
            end = len(data) + len(chunk)
            if end > _INT32_MAX:
                raise ComputeError("String byte offset exceeds signed 32-bit range")
            offsets.append(end)
            data.extend(chunk)
        return cls(offsets, data)

    def slice(self, row_offset: int, row_count: int) -> Self:
        start_byte = self.offsets[row_offset]
        stop_row = row_offset + row_count
        end_byte = self.offsets[stop_row]
        offsets = array(
            INDEX_TYPECODE, (self.offsets[i] - start_byte for i in range(row_offset, stop_row + 1))
        )
        return type(self)(offsets, self.data[start_byte:end_byte])

    def check_invariants(self, validity: Bitmap) -> None:
        _require_invariant(len(self.offsets) == len(validity) + 1, "incorrect string offset count")
        _require_invariant(self.offsets[0] == 0, "first string offset must be zero")
        _require_invariant(
            self.offsets[-1] == len(self.data), "final string offset differs from byte count"
        )
        for i, (start, end) in enumerate(pairwise(self.offsets)):
            _require_invariant(
                start <= end <= len(self.data), "string offset out of order or out of bounds"
            )
            _require_invariant(
                validity.get(i) or start == end, "nonempty string at a null position"
            )
            try:
                self.data[start:end].decode("utf-8")
            except UnicodeDecodeError as error:
                raise InvariantViolation(f"invalid UTF-8 at position {i}") from error


def _utf8_chunks(values: Iterable[str | None]) -> Iterator[bytes]:
    for i, value in enumerate(values):
        try:
            yield b"" if value is None else value.encode("utf-8")
        except UnicodeEncodeError as error:
            raise SchemaError(f"String cannot store invalid UTF-8 text at position {i}") from error


@dataclass(slots=True)
class _CategoricalStorage:
    """One signed 32-bit code per row into a dictionary of distinct strings.

    Codes of valid rows index the dictionary, and null rows hold code 0.
    Entries appear in order of first occurrence when built from values.
    """

    codes: array[int]
    dictionary: tuple[str, ...]

    @classmethod
    def from_strings(cls, values: Iterable[str | None]) -> Self:
        lookup: dict[str, int] = {}
        codes = array(INDEX_TYPECODE)
        for value in values:
            code = 0 if value is None else lookup.setdefault(value, len(lookup))
            if code > _INT32_MAX:
                raise ComputeError("Categorical code exceeds signed 32-bit range")
            codes.append(code)
        return cls(codes, tuple(lookup))

    def check_invariants(self, validity: Bitmap) -> None:
        _require_invariant(len(self.codes) == len(validity), "incorrect categorical code count")
        _require_invariant(
            all(type(s) is str for s in self.dictionary), "expected string dictionary entries"
        )
        _require_invariant(
            len(set(self.dictionary)) == len(self.dictionary), "duplicate dictionary entry"
        )
        for i, code in enumerate(self.codes):
            if validity.get(i):
                _require_invariant(
                    0 <= code < len(self.dictionary), "categorical code out of range"
                )
            else:
                _require_invariant(code == 0, "nonzero code at a null position")


type _Storage = array[int] | array[float] | Bitmap | _StringStorage | _CategoricalStorage


@overload
def _checked_array(values: object, typecode: Literal["q", "i"]) -> array[int]: ...


@overload
def _checked_array(values: object, typecode: Literal["d"]) -> array[float]: ...


def _checked_array(values: object, typecode: str) -> array[int] | array[float]:
    if not isinstance(values, array):
        raise InvariantViolation("expected an array")
    _require_invariant(values.typecode == typecode, "incorrect array typecode")
    return values


def _check_bitmap(bitmap: object, length: int) -> None:
    if not isinstance(bitmap, Bitmap):
        raise InvariantViolation("expected a Bitmap")
    _require_invariant(len(bitmap) == length, "bitmap length differs from column length")
    packed = bitmap.to_bytes()
    _require_invariant(len(packed) == packed_size(length), "incorrect bitmap byte count")
    used = length % 8
    _require_invariant(used == 0 or packed[-1] >> used == 0, "nonzero bitmap padding")


def _build_storage(values: Iterable[object], dtype: DType) -> tuple[_Storage, Bitmap]:
    valid = bytearray()

    def checked_values() -> Iterator[CellValue]:
        for position, value in enumerate(values):
            if not dtype.accepts(value):
                if dtype is Int64 and type(value) is int:
                    raise ComputeError(f"Int64 overflow at position {position}")
                raise SchemaError(
                    f"{dtype.value} cannot store {type(value).__name__} at position {position}"
                )
            valid.append(value is not None)
            yield cast(CellValue, value)

    scalars = checked_values()
    storage: _Storage
    if dtype is String:
        storage = _StringStorage.from_chunks(_utf8_chunks(cast(Iterable[str | None], scalars)))
    elif dtype is Categorical:
        storage = _CategoricalStorage.from_strings(cast(Iterable[str | None], scalars))
    elif dtype is Boolean:
        storage = Bitmap.from_bools(value is True for value in scalars)
    elif dtype is Int64:
        storage = array("q", (v or 0 for v in cast(Iterable[int | None], scalars)))
    else:
        storage = array(
            "d", (0.0 if v is None else v for v in cast(Iterable[float | None], scalars))
        )
    return storage, Bitmap.from_bools(map(bool, valid))


class Column:
    """Internal nullable column. Borrowed physical buffers must only be read."""

    __slots__ = ("_dtype", "_values", "_validity", "_length", "_null_count")

    def __init__(self, values: Iterable[object], dtype: DType) -> None:
        if not isinstance(dtype, DType):
            raise SchemaError(f"Unsupported column dtype: {dtype!r}")

        self._init_storage(dtype, *_build_storage(values, dtype))

    def _init_storage(
        self, dtype: DType, values: _Storage, validity: Bitmap, *, verify: bool = False
    ) -> None:
        if not isinstance(validity, Bitmap):
            raise InvariantViolation("expected a Bitmap")
        self._dtype = dtype
        self._values = values
        self._validity = validity
        self._length = len(validity)
        self._null_count = self._length - validity.popcount()
        if verify or DEBUG_INVARIANTS:
            self.check_invariants()

    def with_storage(
        self, values: _Storage, validity: Bitmap, *, dtype: DType | None = None
    ) -> Self:
        return self.from_storage(self._dtype if dtype is None else dtype, values, validity)

    @classmethod
    def from_storage(
        cls, dtype: DType, values: _Storage, validity: Bitmap, *, verify: bool = False
    ) -> Self:
        """Take ownership of values and validity, optionally requiring full validation."""
        result = cls.__new__(cls)
        result._init_storage(dtype, values, validity, verify=verify)
        return result

    @classmethod
    def from_list(cls, values: Iterable[object], dtype: DType) -> Self:
        """Consume an iterable of nullable scalars using the explicit dtype."""
        return cls(values, dtype)

    @property
    def dtype(self) -> DType:
        return self._dtype

    @property
    def validity(self) -> Bitmap:
        return self._validity

    @property
    def storage(self) -> _Storage:
        """Borrow physical buffers for reading. Column retains ownership."""
        if self.dtype is Boolean:
            return self.boolean_storage()
        if self.dtype is String:
            return self.string_storage()
        if self.dtype is Categorical:
            return self.categorical_storage()
        return self.numeric_storage()

    def int64_storage(self) -> array[int]:
        _require_invariant(self.dtype is Int64, "expected Int64 dtype")
        return _checked_array(self._values, "q")

    def float64_storage(self) -> array[float]:
        _require_invariant(self.dtype is Float64, "expected Float64 dtype")
        return _checked_array(self._values, "d")

    def numeric_storage(self) -> array[int] | array[float]:
        if self.dtype is Int64:
            return self.int64_storage()
        if self.dtype is Float64:
            return self.float64_storage()
        raise InvariantViolation("unsupported column dtype")

    def boolean_storage(self) -> Bitmap:
        if self.dtype is not Boolean or not isinstance(self._values, Bitmap):
            raise InvariantViolation("expected a Bitmap")
        return self._values

    def string_storage(self) -> _StringStorage:
        if self.dtype is not String or not isinstance(self._values, _StringStorage):
            raise InvariantViolation("expected string storage")
        _checked_array(self._values.offsets, INDEX_TYPECODE)
        _require_invariant(isinstance(self._values.data, bytearray), "expected a UTF-8 bytearray")
        return self._values

    def categorical_storage(self) -> _CategoricalStorage:
        if self.dtype is not Categorical or not isinstance(self._values, _CategoricalStorage):
            raise InvariantViolation("expected categorical storage")
        _checked_array(self._values.codes, INDEX_TYPECODE)
        _require_invariant(type(self._values.dictionary) is tuple, "expected a dictionary tuple")
        return self._values

    @property
    def null_count(self) -> int:
        return self._null_count

    def __len__(self) -> int:
        return self._length

    def _check_index(self, index: int) -> None:
        if type(index) is not int:
            raise TypeError("column index must be an int")
        if not 0 <= index < self._length:
            raise IndexError(f"row {index} out of range for length {self._length}")

    def get(self, index: int) -> CellValue:
        """Read a zero-based position. Indices must be built-in integers."""
        self._check_index(index)
        return self._get_at(index)

    def _get_at(self, index: int) -> CellValue:
        if not self._validity.get(index):
            return None
        values = self.storage
        if isinstance(values, Bitmap):
            return values.get(index)
        if isinstance(values, _StringStorage):
            return values.data[values.offsets[index] : values.offsets[index + 1]].decode("utf-8")
        if isinstance(values, _CategoricalStorage):
            return values.dictionary[values.codes[index]]
        return values[index]

    def to_list(self) -> list[CellValue]:
        return [self._get_at(index) for index in range(self._length)]

    def _concat(self, other: Column) -> Self:
        """Append a column with the same dtype, rebuilding text storage from logical values."""
        if self.dtype is Int64:
            return self.with_storage(
                self.int64_storage() + other.int64_storage(), self.validity._concat(other.validity)
            )
        if self.dtype is Float64:
            return self.with_storage(
                self.float64_storage() + other.float64_storage(),
                self.validity._concat(other.validity),
            )
        if self.dtype is Boolean:
            return self.with_storage(
                self.boolean_storage()._concat(other.boolean_storage()),
                self.validity._concat(other.validity),
            )
        return type(self)(
            (column.get(i) for column in (self, other) for i in range(len(column))), self.dtype
        )

    def _null_mask(self, *, is_null: bool) -> Self:
        values = ~self._validity if is_null else self._validity.slice(0, len(self))
        return self.with_storage(values, Bitmap(len(self), True), dtype=Boolean)

    def fill_null(self, value: object) -> Self:
        """Replace null positions with one strictly compatible scalar."""
        replacement = Column((value,), self.dtype)
        if value is None or self.null_count == 0:
            return self.slice(0, len(self))
        if self.dtype is Boolean:
            values = self.boolean_storage()
            filled = values | ~self._validity if value is True else values.slice(0, len(self))
            return self.with_storage(filled, Bitmap(len(self), True))
        if self.dtype.is_numeric:

            def fill[T: (int, float)](values: array[T], item: T) -> array[T]:
                filled = values[:]
                for i in range(len(self)):
                    if not self._validity.get(i):
                        filled[i] = item
                return filled

            if self.dtype is Int64:
                numeric: array[int] | array[float] = fill(
                    self.int64_storage(), replacement.int64_storage()[0]
                )
            else:
                numeric = fill(self.float64_storage(), replacement.float64_storage()[0])
            return self.with_storage(numeric, Bitmap(len(self), True))
        return type(self)(
            (self.get(i) if self._validity.get(i) else value for i in range(len(self))), self.dtype
        )

    def slice(self, offset: int, length: int) -> Self:
        """Copy a range wholly inside the column. An empty range may start at the end."""
        if type(offset) is not int or type(length) is not int:
            raise TypeError("slice offset and length must be ints")
        if length < 0:
            raise ValueError("slice length must be nonnegative")
        if offset < 0 or offset + length > self._length:
            raise IndexError(
                f"slice [{offset}, {offset + length}) out of range for length {self._length}"
            )
        validity = self._validity.slice(offset, length)
        values = self.storage
        selected: _Storage
        if isinstance(values, (Bitmap, _StringStorage)):
            selected = values.slice(offset, length)
        elif isinstance(values, _CategoricalStorage):
            selected = _CategoricalStorage(
                values.codes[offset : offset + length], values.dictionary
            )
        else:
            selected = values[offset : offset + length]
        return self.with_storage(selected, validity)

    def take(self, indices: Iterable[int]) -> Self:
        """Copy the selected positions in order, including repeated positions."""
        if self.dtype not in (String, Categorical):
            return self.from_list((self.get(index) for index in indices), self._dtype)

        valid = bytearray()

        def checked_indices() -> Iterator[int]:
            for index in indices:
                self._check_index(index)
                valid.append(self._validity.get(index))
                yield index

        checked = checked_indices()
        first = next(checked, None)
        positions = () if first is None else chain((first,), checked)
        selected: _StringStorage | _CategoricalStorage
        if self.dtype is String:
            values = self.string_storage()
            data = memoryview(values.data)
            selected = _StringStorage.from_chunks(
                data[values.offsets[i] : values.offsets[i + 1]] for i in positions
            )
        else:
            categories = self.categorical_storage()
            codes = array(INDEX_TYPECODE, (categories.codes[i] for i in positions))
            selected = _CategoricalStorage(codes, categories.dictionary)
        return self.with_storage(selected, Bitmap.from_bools(map(bool, valid)))

    def check_invariants(self) -> None:
        """Raise InvariantViolation for inconsistent metadata or physical buffers."""
        _check_bitmap(self._validity, self._length)
        _require_invariant(
            self._null_count == self._length - self._validity.popcount(), "incorrect null count"
        )
        values = self.storage
        if isinstance(values, (_StringStorage, _CategoricalStorage)):
            values.check_invariants(self._validity)
            return
        if isinstance(values, Bitmap):
            _check_bitmap(values, self._length)
        else:
            _require_invariant(
                len(values) == self._length, "value length differs from column length"
            )

        for index in range(self._length):
            if not self._validity.get(index):
                value = values.get(index) if isinstance(values, Bitmap) else values[index]
                _require_invariant(value == 0, "nonzero value at a null position")
                if self._dtype is Float64:
                    _require_invariant(
                        copysign(1.0, value) == 1.0, "negative zero at a null position"
                    )
