"""MiniFrame's CSV reader and writer."""

import os
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from enum import Enum, auto
from typing import Final, NamedTuple

from ..column import Column
from ..dtype import Boolean, Categorical, CellValue, DType, Float64, Int64, String
from ..errors import ComputeError, SchemaError, ShapeError
from ..expr import check_name
from ..frame import DataFrame
from ..kernels.cast import to_float, to_int
from ._atomic import atomic_write
from ._path import text_path

_BOOLEANS: Final = {"true": True, "false": False}
_NONFINITE: Final = {token: float(token) for token in ("nan", "inf", "-inf")}
_FIRST_DATA_RECORD: Final = 2
_SPECIAL_CHARACTERS: Final = frozenset(',"\r\n')
_LINE_ENDINGS: Final = ("\r", "\n", "\r\n")

type _Cells = list[str | None]


class _State(Enum):
    FIELD_START = auto()
    UNQUOTED = auto()
    QUOTED = auto()
    AFTER_QUOTE = auto()


class _Field(NamedTuple):
    text: str
    quoted: bool


def _parse_records(text: Iterable[str]) -> Iterator[list[_Field]]:
    """Run the CSV state machine over characters, yielding one list of fields per record.

    Takes O(n) time for n characters and O(m) auxiliary space for a longest record of m.
    """
    state = _State.FIELD_START
    record: list[_Field] = []
    buffer: list[str] = []
    number = 1
    after_carriage_return = False

    def malformed(problem: str) -> ComputeError:
        return ComputeError(f"CSV record {number}, field {len(record) + 1}: {problem}")

    def finish_field() -> None:
        record.append(_Field("".join(buffer), state is _State.AFTER_QUOTE))
        buffer.clear()

    for char in text:
        if after_carriage_return:
            after_carriage_return = False
            if char == "\n":
                continue
        if state is _State.QUOTED:
            if char == '"':
                state = _State.AFTER_QUOTE
            else:
                buffer.append(char)
        elif state is _State.AFTER_QUOTE and char == '"':
            buffer.append(char)
            state = _State.QUOTED
        elif char == ",":
            finish_field()
            state = _State.FIELD_START
        elif char == "\r" or char == "\n":
            finish_field()
            yield record
            record = []
            number += 1
            state = _State.FIELD_START
            after_carriage_return = char == "\r"
        elif state is _State.AFTER_QUOTE:
            raise malformed(f"unexpected {char!r} after a closing quote")
        elif char != '"':
            buffer.append(char)
            state = _State.UNQUOTED
        elif state is _State.UNQUOTED:
            raise malformed("quote inside an unquoted field")
        else:
            state = _State.QUOTED

    if state is _State.QUOTED:
        raise malformed("unterminated quoted field")
    if record or state is not _State.FIELD_START:
        finish_field()
        yield record


def _column_names(header: list[_Field]) -> list[str]:
    seen: set[str] = set()
    for field in header:
        if field.text in seen:
            raise SchemaError(f"CSV header: duplicate column name {field.text!r}")
        seen.add(field.text)
    return [field.text for field in header]


def _collect_cells(
    records: Iterable[list[_Field]], width: int, null_values: frozenset[str]
) -> list[_Cells]:
    columns: list[_Cells] = [[] for _ in range(width)]
    for number, record in enumerate(records, _FIRST_DATA_RECORD):
        if len(record) != width:
            raise ShapeError(f"CSV record {number}: expected {width} fields, found {len(record)}")
        for cells, field in zip(columns, record, strict=True):
            is_null = not field.quoted and field.text in null_values
            cells.append(None if is_null else field.text)
    return columns


def _to_bool(value: str) -> bool:
    result = _BOOLEANS.get(value.lower())
    if result is None:
        raise ValueError("expected true or false")
    return result


def _to_csv_float(value: str) -> float:
    special = _NONFINITE.get(value)
    return to_float(value) if special is None else special


_INFERENCE_ORDER: Final[tuple[tuple[DType, Callable[[str], CellValue]], ...]] = (
    (Int64, to_int),
    (Float64, to_float),
    (Boolean, _to_bool),
)
_CONVERTERS: Final[dict[DType, Callable[[str], CellValue]]] = {
    Int64: to_int,
    Float64: _to_csv_float,
    Boolean: _to_bool,
    String: str,
    Categorical: str,
}


def _accepts_all(convert: Callable[[str], CellValue], cells: _Cells) -> bool:
    try:
        for value in cells:
            if value is not None:
                convert(value)
    except ValueError:
        return False
    return True


def _infer_dtype(cells: _Cells) -> DType:
    """Return the first dtype accepting every non-null cell, in at most three passes."""
    if any(value is not None for value in cells):
        for dtype, convert in _INFERENCE_ORDER:
            if _accepts_all(convert, cells):
                return dtype
    return String


def _build_column(name: str, cells: _Cells, dtype: DType) -> Column:
    convert = _CONVERTERS[dtype]

    def converted() -> Iterator[CellValue]:
        for number, value in enumerate(cells, _FIRST_DATA_RECORD):
            try:
                yield None if value is None else convert(value)
            except ValueError as error:
                raise ComputeError(
                    f"CSV column {name!r}, record {number}: cannot convert to {dtype.value}: "
                    f"{error}"
                ) from error

    return Column(converted(), dtype)


def _checked_schema(schema: Mapping[str, DType] | None) -> dict[str, DType]:
    if schema is None:
        return {}
    if not isinstance(schema, Mapping):
        raise SchemaError("schema must be a mapping")
    result = {}
    for name, dtype in schema.items():
        if not isinstance(dtype, DType):
            raise SchemaError(f"invalid dtype for {name!r}")
        result[check_name(name)] = dtype
    return result


def _checked_null_values(null_values: Sequence[str]) -> frozenset[str]:
    if (
        not isinstance(null_values, Sequence)
        or isinstance(null_values, (str, bytes, bytearray))
        or any(type(marker) is not str for marker in null_values)
    ):
        raise TypeError("null_values must be a sequence of strings")
    return frozenset(null_values)


def _decode_csv(data: bytes, schema: dict[str, DType], null_values: frozenset[str]) -> DataFrame:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ComputeError(f"CSV input: invalid UTF-8 at byte {error.start}") from error
    records = _parse_records(text)
    header = next(records, None)
    if header is None:
        return DataFrame(schema=schema)
    names = _column_names(header)
    present = set(names)
    unknown = [name for name in schema if name not in present]
    if unknown:
        raise SchemaError(f"schema columns missing from CSV header: {unknown!r}")
    columns: dict[str, Column] = {}
    height = 0
    for name, cells in zip(names, _collect_cells(records, len(names), null_values), strict=True):
        height = len(cells)
        dtype = schema[name] if name in schema else _infer_dtype(cells)
        columns[name] = _build_column(name, cells, dtype)
    return DataFrame._from_columns(columns, height)


def read_csv(
    path: str | os.PathLike[str],
    *,
    schema: Mapping[str, DType] | None = None,
    null_values: Sequence[str] = ("",),
) -> DataFrame:
    """Read a comma-separated UTF-8 file whose first record is the header.

    Schema entries override inference by column name. Other columns infer Int64, Float64,
    Boolean or String, in that order, from all their non-null values. Columns without non-null
    values infer String. Explicit Float64 also accepts exactly nan, inf and -inf.

    Unquoted fields equal to a null marker are null. Quoted fields are literal, and quoting does
    not affect inference. A blank record is one empty unquoted field. An empty file yields the
    schema's typed empty columns. Reading a file from write_csv(df, path, null_value=null_value)
    with schema=df.schema and null_values=(null_value,) restores every logical value except NaN
    payloads, since the writer takes one null_value and the reader a sequence of null_values.

    Invalid argument types raise TypeError. Invalid schemas and duplicate header names raise
    SchemaError. Records of the wrong width raise ShapeError. Malformed quoting, invalid UTF-8
    and failed explicit conversions raise ComputeError. Filesystem OSError subclasses propagate.

    Parsing takes O(n) time for n characters. Each column then costs at most three inference passes
    and one conversion pass, which add numeric parsing and storage construction. Auxiliary space
    is O(n), since every field is held before conversion.
    """
    filename = text_path(path)
    dtypes = _checked_schema(schema)
    markers = _checked_null_values(null_values)
    with open(filename, "rb") as stream:
        data = stream.read()
    return _decode_csv(data, dtypes, markers)


def _escape(text: str) -> str:
    """Quote a field that is empty or contains a delimiter, a quote or a line break."""
    if text and _SPECIAL_CHARACTERS.isdisjoint(text):
        return text
    return '"' + text.replace('"', '""') + '"'


def _format_value(value: CellValue, null_value: str) -> str:
    if value is None:
        return null_value
    if isinstance(value, bool):
        token = "true" if value else "false"
    else:
        token = value if isinstance(value, str) else repr(value)
    return f'"{token}"' if token == null_value else _escape(token)


def _encode_record(fields: Iterable[str], line_ending: str, number: int) -> bytes:
    try:
        return (",".join(fields) + line_ending).encode("utf-8")
    except UnicodeEncodeError as error:
        raise SchemaError(f"CSV record {number}: invalid UTF-8 text") from error


def _encode_csv(df: DataFrame, null_value: str, line_ending: str) -> Iterator[bytes]:
    if not df.width:
        return
    yield _encode_record(map(_escape, df.columns), line_ending, 1)
    columns = tuple(df._columns.values())
    for row in range(df.height):
        fields = (_format_value(column.get(row), null_value) for column in columns)
        yield _encode_record(fields, line_ending, row + _FIRST_DATA_RECORD)


def _check_null_value(null_value: str) -> None:
    if type(null_value) is not str:
        raise TypeError("null_value must be a string")
    if not _SPECIAL_CHARACTERS.isdisjoint(null_value):
        raise ValueError("null_value must not contain commas, quotes or line breaks")
    try:
        null_value.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ValueError("null_value must be valid UTF-8 text") from error


def _check_line_ending(line_ending: str) -> None:
    if type(line_ending) is not str:
        raise TypeError("line_ending must be a string")
    if line_ending not in _LINE_ENDINGS:
        raise ValueError(f"line_ending must be one of {_LINE_ENDINGS!r}")


def write_csv(
    df: DataFrame,
    path: str | os.PathLike[str],
    *,
    null_value: str = "",
    line_ending: str = "\r\n",
) -> None:
    """Atomically replace path with a comma-separated UTF-8 file whose first record is the header.

    Nulls are written as the unquoted null_value. Empty strings and values spelled like null_value
    are quoted. CSV stores no dtypes, so reading the file back with schema=df.schema and
    null_values=(null_value,) restores every logical value except NaN payloads.

    Line_ending is CR, LF or CRLF. A frame without rows and columns writes an empty file. Rows
    without columns raise ShapeError. Invalid argument types raise TypeError, invalid null_value
    or line_ending contents raise ValueError, and text that is not valid UTF-8 raises SchemaError.

    File replacement and permissions follow write_mf: failures before replacement leave the
    destination unchanged, filesystem OSError subclasses propagate and no fsync is used.

    Time covers each cell access and its numeric formatting, plus escaping and encoding linear in
    the written bytes. Auxiliary space is proportional to the largest record.
    """
    if not isinstance(df, DataFrame):
        raise TypeError("df must be a DataFrame")
    filename = text_path(path)
    _check_null_value(null_value)
    _check_line_ending(line_ending)
    if df.height and not df.width:
        raise ShapeError("CSV cannot store rows without columns")
    atomic_write(filename, _encode_csv(df, null_value, line_ending), "CSV")
