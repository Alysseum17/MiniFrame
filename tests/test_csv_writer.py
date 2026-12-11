import csv
import os
from collections.abc import Buffer, Callable
from dataclasses import dataclass
from errno import EACCES, EIO, ENOENT, ENOSPC
from io import BufferedWriter, FileIO, StringIO
from math import inf, isnan, nan, nextafter
from pathlib import Path
from stat import S_IMODE
from tempfile import TemporaryDirectory
from typing import BinaryIO, cast

import pytest
from helpers import assert_frame_consistent
from hypothesis import example, given
from hypothesis import strategies as st
from strategies import scalar_bits, values

import miniframe as mf
from miniframe import (
    Boolean,
    Categorical,
    CellValue,
    DataFrame,
    DType,
    Float64,
    Int64,
    SchemaError,
    ShapeError,
    String,
)
from miniframe.dtype import INT64_MAX, INT64_MIN
from miniframe.io import _atomic

LINE_ENDINGS = ["\r", "\n", "\r\n"]
FLOAT_MAX = 1.7976931348623157e308
FLOAT_MIN_NORMAL = 2.2250738585072014e-308
FLOAT_EXTREMES = [
    FLOAT_MAX,
    -FLOAT_MAX,
    FLOAT_MIN_NORMAL,
    nextafter(FLOAT_MIN_NORMAL, 0.0),
    5e-324,
    -5e-324,
    0.1,
    1e16,
    1e-5,
    nextafter(1.0, 2.0),
    2.0**53,
    0.0,
    -0.0,
    inf,
    -inf,
    nan,
    -nan,
]


def logical(value: CellValue) -> object:
    if isinstance(value, float) and isnan(value):
        return "NaN", float
    return type(value), scalar_bits(value)


def assert_logical(
    df: DataFrame, schema: dict[str, DType], data: dict[str, list[CellValue]], height: int
) -> None:
    assert df.columns == list(schema)
    assert df.schema == schema
    assert df.shape == (height, len(schema))
    assert_frame_consistent(df)
    for name, expected in data.items():
        assert list(map(logical, df[name].to_list())) == list(map(logical, expected))


def assert_roundtrip(
    path: Path,
    schema: dict[str, DType],
    data: dict[str, list[CellValue]],
    null_value: str = "",
    line_ending: str = "\r\n",
) -> None:
    df = DataFrame(data, schema=schema)
    mf.write_csv(df, path, null_value=null_value, line_ending=line_ending)
    restored = mf.read_csv(path, schema=df.schema, null_values=(null_value,))
    assert_logical(restored, schema, data, df.height)


@pytest.mark.parametrize("line_ending", LINE_ENDINGS)
def test_exact_bytes_order_and_line_endings(tmp_path: Path, line_ending: str) -> None:
    path = tmp_path / "data.csv"
    df = DataFrame({"z": [2, None, -1], "a": ["x", "", None], "b": [True, False, None]})
    mf.write_csv(df, path, line_ending=line_ending)
    records = [b"z,a,b", b"2,x,true", b',"",false', b"-1,,", b""]
    assert path.read_bytes() == line_ending.encode().join(records)


def test_defaults_and_path_types(tmp_path: Path) -> None:
    df = DataFrame({"a": [1, None]})
    for path in (tmp_path / "path.csv", tmp_path / "text.csv"):
        target = path if path.name == "path.csv" else str(path)
        mf.write_csv(df, target)
        assert path.read_bytes() == b"a\r\n1\r\n\r\n"
    assert sorted(tmp_path.iterdir()) == [tmp_path / "path.csv", tmp_path / "text.csv"]


@pytest.mark.parametrize(
    ("text", "field"),
    [
        ("hello", "hello"),
        ("a,b", '"a,b"'),
        ('a"b', '"a""b"'),
        ('"', '""""'),
        ("", '""'),
        ("a\rb", '"a\rb"'),
        ("a\nb", '"a\nb"'),
        ("a\r\nb", '"a\r\nb"'),
        (" a\t", " a\t"),
        ("é猫🍋\0", "é猫🍋\0"),
        ("﻿a", "﻿a"),
        ("a b", "a b"),
    ],
)
def test_field_escaping_in_headers_and_values(tmp_path: Path, text: str, field: str) -> None:
    path = tmp_path / "data.csv"
    for dtype in (String, Categorical):
        mf.write_csv(DataFrame({text: [text]}, schema={text: dtype}), path, line_ending="\n")
        assert path.read_bytes() == f"{field}\n{field}\n".encode()
        assert_roundtrip(path, {text: dtype}, {text: [text, None]})


@pytest.mark.parametrize(
    ("dtype", "null_value", "cells", "expected"),
    [
        (Int64, "0", [None, 0, 10], ["0", '"0"', "10"]),
        (Int64, str(INT64_MIN), [INT64_MIN, None], [f'"{INT64_MIN}"', str(INT64_MIN)]),
        (Float64, "1.5", [None, 1.5, -1.5], ["1.5", '"1.5"', "-1.5"]),
        (Float64, "-0.0", [None, -0.0, 0.0], ["-0.0", '"-0.0"', "0.0"]),
        (Float64, "nan", [None, nan, inf], ["nan", '"nan"', "inf"]),
        (Float64, "-inf", [None, -inf, inf], ["-inf", '"-inf"', "inf"]),
        (Boolean, "true", [None, True, False], ["true", '"true"', "false"]),
        (Boolean, "false", [None, True, False], ["false", "true", '"false"']),
        (String, "NA", [None, "NA", "", "na"], ["NA", '"NA"', '""', "na"]),
        (String, " ", [None, " ", "  "], [" ", '" "', "  "]),
        (String, "", [None, ""], ["", '""']),
        (Categorical, "猫", [None, "猫", "a"], ["猫", '"猫"', "a"]),
    ],
)
def test_null_marker_collisions(
    tmp_path: Path,
    dtype: DType,
    null_value: str,
    cells: list[CellValue],
    expected: list[str],
) -> None:
    path = tmp_path / "data.csv"
    df = DataFrame({"v": cells}, schema={"v": dtype})
    mf.write_csv(df, path, null_value=null_value, line_ending="\n")
    assert path.read_bytes().decode() == "\n".join(["v", *expected, ""])
    assert_roundtrip(path, {"v": dtype}, {"v": cells}, null_value)


def test_headers_are_never_null_markers(tmp_path: Path) -> None:
    path = tmp_path / "data.csv"
    df = DataFrame({"NA": [None], "": [None]}, schema={"NA": Int64, "": String})
    mf.write_csv(df, path, null_value="NA")
    assert path.read_bytes() == b'NA,""\r\nNA,NA\r\n'
    assert_roundtrip(path, df.schema, {"NA": [None, 1], "": ["NA", None]}, "NA")


def test_only_matching_markers_restore_nulls(tmp_path: Path) -> None:
    path = tmp_path / "data.csv"
    mf.write_csv(DataFrame({"a": ["x", None]}), path, null_value="NA")
    assert mf.read_csv(path)["a"].to_list() == ["x", "NA"]
    assert mf.read_csv(path, null_values=("NA",))["a"].to_list() == ["x", None]


@pytest.mark.parametrize("line_ending", LINE_ENDINGS)
@pytest.mark.parametrize("dtype", list(DType))
def test_single_column_nulls_keep_every_record(
    tmp_path: Path, dtype: DType, line_ending: str
) -> None:
    path = tmp_path / "data.csv"
    for name, header in (("a", "a"), ("", '""')):
        df = DataFrame({name: [None] * 3}, schema={name: dtype})
        mf.write_csv(df, path, line_ending=line_ending)
        assert path.read_bytes() == (header + line_ending * 4).encode()
        assert_roundtrip(path, {name: dtype}, {name: [None] * 3}, "", line_ending)


def test_int64_limits_are_exact(tmp_path: Path) -> None:
    path = tmp_path / "data.csv"
    cells: list[CellValue] = [INT64_MIN, INT64_MAX, 2**53 + 1, -(2**53) - 1, 0, None]
    mf.write_csv(DataFrame({"i": cells}), path, line_ending="\n")
    expected = (
        "i\n-9223372036854775808\n9223372036854775807\n9007199254740993\n-9007199254740993\n0\n\n"
    )
    assert path.read_bytes().decode() == expected
    assert_roundtrip(path, {"i": Int64}, {"i": cells})


def test_float64_extremes_roundtrip(tmp_path: Path) -> None:
    cells: list[CellValue] = [*FLOAT_EXTREMES, None]
    assert_roundtrip(tmp_path / "data.csv", {"f": Float64}, {"f": cells})


def test_float64_special_tokens(tmp_path: Path) -> None:
    path = tmp_path / "data.csv"
    df = DataFrame({"f": [nan, -nan, inf, -inf, 0.0, -0.0]})
    mf.write_csv(df, path, line_ending="\n")
    assert path.read_bytes() == b"f\nnan\nnan\ninf\n-inf\n0.0\n-0.0\n"


def test_categorical_writes_logical_values(tmp_path: Path) -> None:
    path = tmp_path / "data.csv"
    source = DataFrame({"c": ["b", "unused", None, "a", "b"]}, schema={"c": Categorical})
    df = source.filter(mf.col("c") != "unused")
    mf.write_csv(df, path, line_ending="\n")
    assert path.read_bytes() == b"c\nb\na\nb\n"
    nullable = source.tail(3)
    mf.write_csv(nullable, path)
    restored = mf.read_csv(path, schema=nullable.schema)
    assert_logical(restored, {"c": Categorical}, {"c": [None, "a", "b"]}, 3)


def test_empty_frames(tmp_path: Path) -> None:
    path = tmp_path / "data.csv"
    mf.write_csv(DataFrame(), path)
    assert path.read_bytes() == b""
    assert mf.read_csv(path).shape == (0, 0)
    schema = {dtype.value: dtype for dtype in DType} | {"": Int64}
    mf.write_csv(DataFrame(schema=schema), path)
    assert path.read_bytes() == b'Int64,Float64,Boolean,String,Categorical,""\r\n'
    assert_roundtrip(path, schema, {name: [] for name in schema})


def test_rows_without_columns_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "data.csv"
    path.write_bytes(b"old")
    df = DataFrame({"a": [1, 2]}).select()
    assert df.shape == (2, 0)
    with pytest.raises(ShapeError, match="^CSV cannot store rows without columns$"):
        mf.write_csv(df, path)
    assert path.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [path]


class BytePath:
    def __fspath__(self) -> bytes:
        return b"data.csv"


@pytest.mark.parametrize(
    ("argument", "value", "error", "message"),
    [
        ("df", None, TypeError, "df must be a DataFrame"),
        ("df", {"a": [1]}, TypeError, "df must be a DataFrame"),
        ("path", b"data.csv", TypeError, "path must be a str or an os.PathLike returning str"),
        ("path", BytePath(), TypeError, "path must be a str or an os.PathLike returning str"),
        ("path", 1, TypeError, "path must be a str or an os.PathLike returning str"),
        ("null_value", None, TypeError, "null_value must be a string"),
        ("null_value", ("",), TypeError, "null_value must be a string"),
        ("null_value", b"", TypeError, "null_value must be a string"),
        *(
            (
                "null_value",
                f"N{char}A",
                ValueError,
                "null_value must not contain commas, quotes or line breaks",
            )
            for char in ',"\r\n'
        ),
        ("null_value", "\ud800", ValueError, "null_value must be valid UTF-8 text"),
        ("line_ending", None, TypeError, "line_ending must be a string"),
        ("line_ending", b"\n", TypeError, "line_ending must be a string"),
        *(
            (
                "line_ending",
                ending,
                ValueError,
                "line_ending must be one of ('\\r', '\\n', '\\r\\n')",
            )
            for ending in ("", "\n\r", "\n\n", " ", " ")
        ),
    ],
)
def test_invalid_arguments(
    tmp_path: Path, argument: str, value: object, error: type[Exception], message: str
) -> None:
    path = tmp_path / "data.csv"
    path.write_bytes(b"old")
    arguments = {"df": DataFrame({"a": [1]}), "path": path, argument: value}
    with pytest.raises(error) as caught:
        cast(Callable[..., None], mf.write_csv)(**arguments)
    assert str(caught.value) == message
    assert path.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [path]


TEXT = st.text(st.sampled_from('a ,"\r\n\té猫🍋0'), max_size=6) | st.text(max_size=6)
MARKERS = st.sampled_from(["", "NA", " ", "0", "1.5", "-0.0", "nan", "inf", "true", "猫"])
TARGETED: dict[DType, list[CellValue]] = {
    Int64: [0, INT64_MIN, INT64_MAX],
    Float64: [1.5, *FLOAT_EXTREMES],
    Boolean: [True, False],
    String: ["", "NA", " ", "0", "1.5", "nan", "true", "猫", "\r", "\n", "\r\n", ",", '"'],
    Categorical: ["", "NA", " ", "0", "1.5", "nan", "true", "猫", "\r", "\n", "\r\n", ",", '"'],
}


@dataclass(frozen=True)
class Table:
    height: int
    schema: dict[str, DType]
    data: dict[str, list[CellValue]]


@st.composite
def tables(draw: st.DrawFn) -> Table:
    names = draw(st.lists(TEXT, max_size=5, unique=True))
    height = draw(st.integers(0, 8)) if names else 0
    schema = {name: draw(st.sampled_from(list(DType))) for name in names}
    data = {}
    for name, dtype in schema.items():
        targeted = st.sampled_from([None, *TARGETED[dtype]])
        if dtype in (String, Categorical):
            targeted = targeted | TEXT
        data[name] = draw(
            st.lists(targeted, min_size=height, max_size=height) | values(dtype, height)
        )
    return Table(height, schema, data)


MIXED = Table(
    3,
    {"": String, 'q"\r\n,': Categorical, "i": Int64, "f": Float64, "b": Boolean},
    {
        "": ["", None, 'a,"b"\r\n'],
        'q"\r\n,': ["0", "\r", None],
        "i": [0, None, INT64_MIN],
        "f": [-0.0, -inf, None],
        "b": [None, True, False],
    },
)
ONE_NULL_COLUMN = Table(2, {"": Float64}, {"": [None, None]})


def matches_token(field: str, value: CellValue, null_value: str) -> bool:
    if value is None:
        return field == null_value
    if isinstance(value, bool):
        return field == {True: "true", False: "false"}[value]
    if isinstance(value, str):
        return field == value
    return logical(type(value)(field)) == logical(value)


@given(tables(), MARKERS, st.sampled_from(LINE_ENDINGS))
@example(MIXED, "0", "\r")
@example(MIXED, "", "\n")
@example(ONE_NULL_COLUMN, "", "\r\n")
@example(ONE_NULL_COLUMN, "nan", "\r")
def test_full_schema_roundtrip(table: Table, null_value: str, line_ending: str) -> None:
    with TemporaryDirectory() as directory:
        path = Path(directory, "data.csv")
        assert_roundtrip(path, table.schema, table.data, null_value, line_ending)


@given(tables(), MARKERS, st.sampled_from(LINE_ENDINGS))
@example(MIXED, "NA", "\r\n")
@example(ONE_NULL_COLUMN, "", "\r")
def test_writer_matches_standard_csv_reader(
    table: Table, null_value: str, line_ending: str
) -> None:
    df = DataFrame(table.data, schema=table.schema)
    with TemporaryDirectory() as directory:
        path = Path(directory, "data.csv")
        mf.write_csv(df, path, null_value=null_value, line_ending=line_ending)
        text = path.read_bytes().decode("utf-8")
    records = [row or [""] for row in csv.reader(StringIO(text, newline=""), strict=True)]
    if not table.schema:
        assert text == "" and records == []
        return
    assert text.endswith(line_ending)
    assert records[0] == list(table.schema)
    assert len(records) == table.height + 1
    for row, record in enumerate(records[1:]):
        assert len(record) == len(table.schema)
        for field, cells in zip(record, table.data.values(), strict=True):
            assert matches_token(field, cells[row], null_value)


NEW = DataFrame({"a": [1, None, 3], "s": ["x", "", None]})
NEW_BYTES = b'a,s\r\n1,x\r\n,""\r\n3,\r\n'


def destination(tmp_path: Path, existing: bool) -> Path:
    path = tmp_path / "data.csv"
    if existing:
        path.write_bytes(b"old")
        path.chmod(0o640)
    return path


def assert_untouched(path: Path, existing: bool) -> None:
    assert list(path.parent.iterdir()) == ([path] if existing else [])
    if existing:
        assert path.read_bytes() == b"old"
        if os.name == "posix":
            assert S_IMODE(path.stat().st_mode) == 0o640


def assert_retry(path: Path, existing: bool) -> None:
    mf.write_csv(NEW, path)
    assert path.read_bytes() == NEW_BYTES
    assert list(path.parent.iterdir()) == [path]
    if existing and os.name == "posix":
        assert S_IMODE(path.stat().st_mode) == 0o640


class FaultyWriter(BufferedWriter):
    """Fail one operation after the header record has reached the file."""

    def __init__(self, raw: FileIO, stage: str, error: OSError) -> None:
        super().__init__(raw)
        self.stage = stage
        self.error = error
        self.records = 0
        self.closing = False

    def write(self, buffer: Buffer, /) -> int:
        self.records += 1
        if self.records == 1 or self.stage not in ("write", "partial", "short"):
            return super().write(buffer)
        if self.stage != "write":
            written = super().write(memoryview(buffer)[:2])
            if self.stage == "short":
                return written
        raise self.error

    def flush(self) -> None:
        if self.stage == "flush" and not self.closing:
            raise self.error
        super().flush()

    def close(self) -> None:
        if not self.closed:
            self.closing = True
            super().close()
            if self.stage == "close":
                raise self.error


@pytest.mark.parametrize("existing", [False, True], ids=["new", "existing"])
@pytest.mark.parametrize(
    "stage", ["create", "write", "partial", "short", "flush", "close", "replace"]
)
def test_io_failures_leave_destination_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str, existing: bool
) -> None:
    path = destination(tmp_path, existing)
    error = OSError(ENOSPC if stage == "partial" else EIO, f"simulated {stage} failure")
    streams: list[FaultyWriter] = []

    def create(name: Path, mode: str, *, opener: Callable[[str, int], int]) -> BinaryIO:
        assert name.parent == tmp_path
        if stage == "create":
            raise error
        stream = FaultyWriter(FileIO(name, mode, opener=opener), stage, error)
        streams.append(stream)
        return stream

    def replace(source: Path, target: str) -> None:
        assert Path(source).read_bytes() == NEW_BYTES
        raise error

    with monkeypatch.context() as patch:
        patch.setattr(_atomic, "open", create, raising=False)
        if stage == "replace":
            patch.setattr(_atomic.os, "replace", replace)
        with pytest.raises(OSError) as caught:
            mf.write_csv(NEW, path)
    if stage == "short":
        assert (caught.value.errno, caught.value.strerror) == (
            EIO,
            "Short write to CSV temporary file",
        )
    else:
        assert caught.value is error
    assert all(stream.closed for stream in streams)
    assert len(streams) == (stage != "create")
    assert_untouched(path, existing)
    assert_retry(path, existing)


def test_cleanup_failure_keeps_primary_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = destination(tmp_path, existing=True)
    primary = OSError(EIO, "simulated replace failure")
    secondary = PermissionError(EACCES, "simulated unlink failure")

    def fail_replace(source: Path, target: str) -> None:
        raise primary

    def fail_unlink(filename: Path, missing_ok: bool = False) -> None:
        raise secondary

    with monkeypatch.context() as patch:
        patch.setattr(_atomic.os, "replace", fail_replace)
        patch.setattr(Path, "unlink", fail_unlink)
        with pytest.raises(OSError) as caught:
            mf.write_csv(NEW, path)
    assert caught.value is primary
    assert caught.value.__notes__ == [f"CSV temporary file cleanup failed: {secondary}"]
    assert path.read_bytes() == b"old"


@pytest.mark.parametrize("existing", [False, True], ids=["new", "existing"])
@pytest.mark.parametrize(
    ("df", "record"),
    [
        (DataFrame(schema={"\ud800": Int64}), 1),
        (DataFrame({"c": ["ok", "\ud800"]}, schema={"c": Categorical}), 3),
    ],
    ids=["header", "categorical"],
)
def test_encoding_failure_leaves_destination_unchanged(
    tmp_path: Path, df: DataFrame, record: int, existing: bool
) -> None:
    path = destination(tmp_path, existing)
    with pytest.raises(SchemaError, match=f"^CSV record {record}: invalid UTF-8 text$") as caught:
        mf.write_csv(df, path)
    assert isinstance(caught.value.__cause__, UnicodeEncodeError)
    assert_untouched(path, existing)
    assert_retry(path, existing)


def test_unexpected_serialization_error_propagates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = destination(tmp_path, existing=True)
    failure = AssertionError("simulated internal failure")

    def fail(column: object, index: int) -> CellValue:
        raise failure

    with monkeypatch.context() as patch:
        patch.setattr("miniframe.column.Column.get", fail)
        with pytest.raises(AssertionError) as caught:
            mf.write_csv(NEW, path)
    assert caught.value is failure
    assert_untouched(path, existing=True)


def test_missing_directory_names_requested_path(tmp_path: Path) -> None:
    path = tmp_path / "missing" / "data.csv"
    with pytest.raises(FileNotFoundError) as caught:
        mf.write_csv(NEW, path)
    assert (caught.value.errno, caught.value.filename) == (ENOENT, str(path))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
def test_new_file_gets_ordinary_permissions(tmp_path: Path) -> None:
    ordinary, path = tmp_path / "ordinary", tmp_path / "data.csv"
    ordinary.write_bytes(b"")
    mf.write_csv(NEW, path)
    assert S_IMODE(path.stat().st_mode) == S_IMODE(ordinary.stat().st_mode)


def test_documented_roundtrip_rule_restores_every_logical_value(tmp_path: Path) -> None:
    path = tmp_path / "data.csv"
    schema = {"i": Int64, "f": Float64, "b": Boolean, "s": String, "c": Categorical}
    data: dict[str, list[CellValue]] = {
        "i": [None, INT64_MIN, 3],
        "f": [-0.0, None, inf],
        "b": [True, None, False],
        "s": ["NA", "", None],
        "c": ["NA", None, "x"],
    }
    frame = DataFrame(data, schema=schema)
    mf.write_csv(frame, path, null_value="NA")
    restored = mf.read_csv(path, schema=frame.schema, null_values=("NA",))
    assert_logical(restored, schema, data, 3)
    assert mf.read_csv(path, null_values=("NA",)).schema["c"] is String
    with pytest.raises(mf.ComputeError):
        mf.read_csv(path, schema=frame.schema)
    for function in (mf.read_csv, mf.write_csv):
        text = " ".join((function.__doc__ or "").split())
        assert "schema=df.schema and null_values=(null_value,)" in text
