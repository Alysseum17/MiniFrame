import csv
import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from io import StringIO
from math import inf, isnan
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

import pytest
from helpers import assert_frame_consistent
from hypothesis import given
from hypothesis import strategies as st
from strategies import scalar_bits

import miniframe as mf
from miniframe import (
    Boolean,
    Categorical,
    CellValue,
    ComputeError,
    DataFrame,
    DType,
    Float64,
    Int64,
    SchemaError,
    ShapeError,
    String,
)
from miniframe.dtype import INT64_MAX, INT64_MIN
from miniframe.io.csv_io import _parse_records

type Read = Callable[..., DataFrame]


@pytest.fixture
def read(tmp_path: Path) -> Read:
    path = tmp_path / "data.csv"

    def read_text(
        text: str,
        schema: Mapping[str, DType] | None = None,
        null_values: Sequence[str] = ("",),
    ) -> DataFrame:
        path.write_bytes(text.encode("utf-8"))
        return mf.read_csv(path, schema=schema, null_values=null_values)

    return read_text


def assert_frame(
    df: DataFrame, schema: dict[str, DType], rows: Sequence[tuple[CellValue, ...]]
) -> None:
    assert df.columns == list(schema)
    assert df.schema == schema
    assert df.shape == (len(rows), len(schema))
    assert_frame_consistent(df)
    actual = [tuple(map(scalar_bits, row)) for row in df.rows()]
    assert actual == [tuple(map(scalar_bits, row)) for row in rows]


def fields(text: str) -> list[list[tuple[str, bool]]]:
    return [[(field.text, field.quoted) for field in record] for record in _parse_records(text)]


def plain(*texts: str) -> list[tuple[str, bool]]:
    return [(text, False) for text in texts]


def quoted(text: str) -> tuple[str, bool]:
    return text, True


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("", [], id="empty"),
        pytest.param("a", [plain("a")], id="eof-unquoted"),
        pytest.param("a,", [plain("a", "")], id="eof-field-start"),
        pytest.param('"a"', [[quoted("a")]], id="eof-after-quote"),
        pytest.param('""', [[quoted("")]], id="eof-quoted-empty"),
        pytest.param(",", [plain("", "")], id="only-comma"),
        pytest.param("a,b\n", [plain("a", "b")], id="terminated"),
        pytest.param("a\n\n", [plain("a"), plain("")], id="blank-record"),
        pytest.param("\n", [plain("")], id="blank-header"),
        pytest.param("a\rb\nc\r\nd", [plain(x) for x in "abcd"], id="all-separators"),
        pytest.param("a\r\r\nb", [plain("a"), plain(""), plain("b")], id="cr-then-crlf"),
        pytest.param("a\n\rb", [plain("a"), plain(""), plain("b")], id="lf-then-cr"),
        pytest.param('"a"\r\n"b"\r', [[quoted("a")], [quoted("b")]], id="quoted-separators"),
        pytest.param('"a""b"', [[quoted('a"b')]], id="escaped-quote"),
        pytest.param('""""', [[quoted('"')]], id="only-escaped-quote"),
        pytest.param('"a,b",c', [[quoted("a,b"), *plain("c")]], id="embedded-comma"),
        pytest.param('"a\rb\nc\r\nd"', [[quoted("a\rb\nc\r\nd")]], id="embedded-separators"),
        pytest.param('"",', [[quoted(""), *plain("")]], id="quoted-empty-then-empty"),
        pytest.param(" a ,\tb", [plain(" a ", "\tb")], id="whitespace"),
        pytest.param("é,猫🍋\0", [plain("é", "猫🍋\0")], id="unicode"),
        pytest.param("a b\x0bc", [plain("a b\x0bc")], id="other-line-breaks"),
        pytest.param("﻿a", [plain("﻿a")], id="byte-order-mark-kept"),
    ],
)
def test_state_machine(text: str, expected: list[list[tuple[str, bool]]]) -> None:
    assert fields(text) == expected


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('"a', "record 1, field 1: unterminated quoted field"),
        ('x,y\n1,"a""', "record 2, field 2: unterminated quoted field"),
        ('x\r\na"b', "record 2, field 1: quote inside an unquoted field"),
        (' "a"', "record 1, field 1: quote inside an unquoted field"),
        ('x,"a"b', "record 1, field 2: unexpected 'b' after a closing quote"),
        ('x\r"a" \n', "record 2, field 1: unexpected ' ' after a closing quote"),
    ],
)
def test_malformed_quoting(read: Read, text: str, message: str) -> None:
    with pytest.raises(ComputeError) as caught:
        read(text)
    assert str(caught.value) == f"CSV {message}"


def test_intentional_differences_from_standard_csv_module() -> None:
    assert list(csv.reader(StringIO('a"b\n\n"c"d\n', newline=""))) == [['a"b'], [], ["cd"]]
    assert fields("a\n\n") == [plain("a"), plain("")]
    for text, reason in (
        ('a"b', "quote inside an unquoted field"),
        ('"c"d', "unexpected 'd' after a closing quote"),
        ('"e', "unterminated quoted field"),
    ):
        with pytest.raises(ComputeError, match=f"^CSV record 1, field 1: {reason}$"):
            fields(text)


def test_long_fields_keep_exact_content() -> None:
    content = 'x"y,\r\n' * 20_000
    text = '"' + content.replace('"', '""') + '"'
    assert fields(text) == [[quoted(content)]]


def test_empty_and_header_only_inputs(read: Read) -> None:
    assert_frame(read(""), {}, [])
    every_dtype = {dtype.value: dtype for dtype in DType}
    assert_frame(read("", every_dtype), every_dtype, [])
    for text in ("b,a", "b,a\r\n"):
        assert_frame(read(text), {"b": String, "a": String}, [])
        assert_frame(read(text, {"a": Int64}), {"b": String, "a": Int64}, [])


def test_headers_keep_order_text_and_empty_names(read: Read) -> None:
    text = 'z, a ,猫,"q""\n",\n1,2,3,4,5\n'
    names = ["z", " a ", "猫", 'q"\n', ""]
    assert_frame(read(text), dict.fromkeys(names, Int64), [(1, 2, 3, 4, 5)])
    assert_frame(read("NA,\n1,2", null_values=("NA", "")), {"NA": Int64, "": Int64}, [(1, 2)])


@pytest.mark.parametrize(("text", "name"), [("a,b,a", "a"), (',""', ""), ('é,"é"\n1', "é")])
def test_duplicate_header_names(read: Read, text: str, name: str) -> None:
    with pytest.raises(SchemaError) as caught:
        read(text)
    assert str(caught.value) == f"CSV header: duplicate column name {name!r}"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("a,b\n1,2\n3", "record 3: expected 2 fields, found 1"),
        ("a,b\n1,2,", "record 2: expected 2 fields, found 3"),
        ("a,b\n1,2\n\n", "record 3: expected 2 fields, found 1"),
        ("a\n1,2", "record 2: expected 1 fields, found 2"),
    ],
)
def test_record_widths(read: Read, text: str, message: str) -> None:
    with pytest.raises(ShapeError) as caught:
        read(text)
    assert str(caught.value) == f"CSV {message}"


def test_blank_records_are_values_in_single_column_files(read: Read) -> None:
    assert_frame(read("a\n\n1\r\n\r\n"), {"a": Int64}, [(None,), (1,), (None,)])
    assert_frame(read("\n\n"), {"": String}, [(None,)])


@pytest.mark.parametrize(
    ("data", "position"), [(b"a\n\xff", 2), (b"\xc3", 0), (b"a,b\n\xed\xa0\x80", 4)]
)
def test_invalid_utf8(tmp_path: Path, data: bytes, position: int) -> None:
    path = tmp_path / "invalid.csv"
    path.write_bytes(data)
    with pytest.raises(ComputeError) as caught:
        mf.read_csv(path)
    assert str(caught.value) == f"CSV input: invalid UTF-8 at byte {position}"
    assert isinstance(caught.value.__cause__, UnicodeDecodeError)


def test_null_recognition_respects_quotes_and_exact_markers(read: Read) -> None:
    text = 'a,b\n,""\nNA,"NA"\n na,x\n'
    schema = {"a": String, "b": String}
    assert_frame(read(text), schema, [(None, ""), ("NA", "NA"), (" na", "x")])
    assert_frame(read(text, null_values=["NA"]), schema, [("", ""), (None, "NA"), (" na", "x")])
    assert_frame(read(text, null_values=()), schema, [("", ""), ("NA", "NA"), (" na", "x")])


@pytest.mark.parametrize("dtype", list(DType))
def test_nulls_in_every_dtype(read: Read, dtype: DType) -> None:
    assert_frame(
        read("a,b\n,\n,\n", dict.fromkeys("ab", dtype)),
        {"a": dtype, "b": dtype},
        [
            (None, None),
            (None, None),
        ],
    )


@pytest.mark.parametrize(
    ("cells", "dtype", "expected"),
    [
        pytest.param(["1", "-2", "+003"], Int64, [1, -2, 3], id="int"),
        pytest.param(['"1"', "2"], Int64, [1, 2], id="quoted-int"),
        pytest.param(
            [str(INT64_MIN), str(INT64_MAX)], Int64, [INT64_MIN, INT64_MAX], id="int-limits"
        ),
        pytest.param(["0" * 5000 + "7"], Int64, [7], id="long-int"),
        pytest.param([str(INT64_MAX + 1), "1"], Float64, [2.0**63, 1.0], id="int-overflow"),
        pytest.param(["9" * 5000], String, ["9" * 5000], id="long-overflow"),
        pytest.param(["1", "", "2.5"], Float64, [1.0, None, 2.5], id="float-after-int"),
        pytest.param([".5", "1.", "-2E+3"], Float64, [0.5, 1.0, -2000.0], id="float-grammar"),
        pytest.param(["-0.0", "-0"], Float64, [-0.0, -0.0], id="signed-zero"),
        pytest.param(["0e-9999", "5e-324"], Float64, [0.0, 5e-324], id="float-limits"),
        pytest.param(["9007199254740993.0"], Float64, [2.0**53], id="decimal-rounding"),
        pytest.param(["1." + "0" * 5000], Float64, [1.0], id="long-float"),
        pytest.param(["1e309", "1"], String, ["1e309", "1"], id="float-overflow"),
        pytest.param(["1e-400"], String, ["1e-400"], id="float-underflow"),
        pytest.param(["nan", "inf"], String, ["nan", "inf"], id="nonfinite-text"),
        pytest.param(["1", "nan"], String, ["1", "nan"], id="nonfinite-after-int"),
        pytest.param([" 1"], String, [" 1"], id="padded"),
        pytest.param(["1_0"], String, ["1_0"], id="underscore"),
        pytest.param(["٥"], String, ["٥"], id="unicode-digit"),
        pytest.param(["0x1"], String, ["0x1"], id="hex"),
        pytest.param(["true", "FALSE", "", "tRuE"], Boolean, [True, False, None, True], id="bool"),
        pytest.param(["1", "0"], Int64, [1, 0], id="binary-digits"),
        pytest.param(["true", "1"], String, ["true", "1"], id="bool-and-int"),
        pytest.param(["yes", "no"], String, ["yes", "no"], id="yes-no"),
        pytest.param(["falſe"], String, ["falſe"], id="non-ascii-bool"),
        pytest.param(["1", '""'], String, ["1", ""], id="quoted-empty"),
        pytest.param(["", ""], String, [None, None], id="all-null"),
        pytest.param(["a", "a"], String, ["a", "a"], id="text"),
    ],
)
def test_inference(read: Read, cells: list[str], dtype: DType, expected: list[CellValue]) -> None:
    text = "\n".join(["key,value", *(f"k,{cell}" for cell in cells)])
    rows = [("k", value) for value in expected]
    assert_frame(read(text), {"key": String, "value": dtype}, rows)


def test_inference_uses_late_values(read: Read) -> None:
    text = "a\n" + "1\n" * 500 + "x\n"
    assert_frame(read(text), {"a": String}, [("1",)] * 500 + [("x",)])


def test_explicit_schemas_override_inference_and_keep_header_order(read: Read) -> None:
    text = "i,f,b,s,c\n1,2,true,3,x\n,,,,\n-0,-0,FALSE,nan,x\n"
    complete = {"c": Categorical, "s": String, "b": Boolean, "f": Float64, "i": Int64}
    rows: list[tuple[CellValue, ...]] = [
        (1, 2.0, True, "3", "x"),
        (None, None, None, None, None),
        (0, -0.0, False, "nan", "x"),
    ]
    ordered = {name: complete[name] for name in "ifbsc"}
    assert_frame(read(text, complete), ordered, rows)
    partial = {"c": Categorical, "f": Float64}
    assert_frame(read(text, partial), ordered, rows)


def test_explicit_float_accepts_canonical_nonfinite_tokens(read: Read) -> None:
    df = read('a\nnan\ninf\n-inf\n"inf"\n\n', {"a": Float64})
    assert df.schema == {"a": Float64}
    values = df["a"].to_list()
    assert isinstance(values[0], float) and isnan(values[0])
    assert values[1:] == [inf, -inf, inf, None]


@pytest.mark.parametrize(
    ("dtype", "cell", "reason"),
    [
        (Int64, "x", "expected a decimal integer"),
        (Int64, "1.0", "expected a decimal integer"),
        (Int64, " 1", "expected a decimal integer"),
        (Int64, '""', "expected a decimal integer"),
        (Int64, str(INT64_MAX + 1), "outside Int64 range"),
        (Int64, str(INT64_MIN - 1), "outside Int64 range"),
        (Int64, "9" * 5000, "outside Int64 range"),
        (Float64, "NaN", "expected a decimal number"),
        (Float64, "+inf", "expected a decimal number"),
        (Float64, "infinity", "expected a decimal number"),
        (Float64, "1e309", "outside Float64 range"),
        (Float64, "-1e-400", "outside Float64 range"),
        (Boolean, "1", "expected true or false"),
        (Boolean, " true", "expected true or false"),
    ],
)
def test_failed_explicit_conversion(read: Read, dtype: DType, cell: str, reason: str) -> None:
    with pytest.raises(ComputeError) as caught:
        read(f"key,v\nk,\nk,{cell}\n", {"v": dtype})
    message = f"CSV column 'v', record 3: cannot convert to {dtype.value}: {reason}"
    assert str(caught.value) == message
    assert isinstance(caught.value.__cause__, ValueError)


@pytest.mark.parametrize(
    ("schema", "message"),
    [
        ([("a", Int64)], "schema must be a mapping"),
        ({1: Int64}, "column name must be a string"),
        ({"a": "Int64"}, "invalid dtype for 'a'"),
        ({"a": int}, "invalid dtype for 'a'"),
        ({"b": Int64, "a": Int64, "": String}, "schema columns missing from CSV header: ['b', '']"),
    ],
)
def test_invalid_schemas(read: Read, schema: object, message: str) -> None:
    with pytest.raises(SchemaError) as caught:
        read("a\n1", cast("Mapping[str, DType]", schema))
    assert str(caught.value) == message


@pytest.mark.parametrize("markers", ["NA", b"NA", None, 1, {"NA"}, ["NA", None], [b"NA"]])
def test_invalid_null_values(read: Read, markers: object) -> None:
    with pytest.raises(TypeError, match="^null_values must be a sequence of strings$"):
        read("a\n1", null_values=cast("Sequence[str]", markers))


class BytePath:
    def __fspath__(self) -> bytes:
        return b"data.csv"


def test_paths_and_filesystem_errors(tmp_path: Path) -> None:
    path = tmp_path / "data.csv"
    path.write_bytes(b"a\n1")
    for valid in (path, str(path)):
        assert_frame(mf.read_csv(valid), {"a": Int64}, [(1,)])
    for invalid in (b"data.csv", BytePath(), None, 0):
        with pytest.raises(TypeError, match="^path must be a str or an os.PathLike returning str$"):
            mf.read_csv(cast("str | os.PathLike[str]", invalid))
    with pytest.raises(FileNotFoundError):
        mf.read_csv(tmp_path / "missing.csv")
    with pytest.raises(OSError):
        mf.read_csv(tmp_path)


@dataclass(frozen=True)
class CsvCase:
    header: list[str]
    rows: list[list[str]]
    text: str


CELLS = st.text(max_size=8) | st.text(st.sampled_from('a ",\r\n\té猫'), max_size=8)


@st.composite
def csv_cases(draw: st.DrawFn) -> CsvCase:
    width = draw(st.integers(1, 4))
    header = draw(st.lists(CELLS, min_size=width, max_size=width, unique=True))
    rows = draw(st.lists(st.lists(CELLS, min_size=width, max_size=width), max_size=6))
    terminator = draw(st.sampled_from(["\r", "\n", "\r\n"]))
    quote_all = draw(st.booleans())
    serialized = []
    for row in [header, *rows]:
        if row == [""] and draw(st.booleans()):
            serialized.append("")
        else:
            target = StringIO(newline="")
            csv.writer(
                target,
                lineterminator="\r\n",
                quoting=csv.QUOTE_ALL if quote_all else csv.QUOTE_MINIMAL,
            ).writerow(row)
            serialized.append(target.getvalue().removesuffix("\r\n"))
    text = terminator.join(serialized)
    if not serialized[-1] or draw(st.booleans()):
        text += terminator
    return CsvCase(header, rows, text)


@given(csv_cases())
def test_parser_matches_standard_csv_module(case: CsvCase) -> None:
    oracle = [row or [""] for row in csv.reader(StringIO(case.text, newline=""), strict=True)]
    assert oracle == [case.header, *case.rows]
    assert [[text for text, _ in record] for record in fields(case.text)] == oracle
    schema = dict.fromkeys(case.header, String)
    with TemporaryDirectory() as directory:
        path = Path(directory, "data.csv")
        path.write_bytes(case.text.encode("utf-8"))
        df = mf.read_csv(path, schema=schema, null_values=())
    assert_frame(df, schema, [tuple(row) for row in case.rows])


CSV_BYTES = st.binary(max_size=64) | st.lists(
    st.sampled_from(
        [b'"', b",", b"\r", b"\n", b"a", b"1", b".5", b"1e999", b"nan", b"true", b"\xff", b"\xc3"]
    ),
    max_size=24,
).map(b"".join)
SCHEMAS = st.none() | st.dictionaries(
    st.sampled_from(["", "a", "1"]), st.sampled_from(list(DType)), max_size=2
)


DOCUMENTED_TEXT_ERRORS = re.compile(
    r"CSV record \d+, field \d+: .+"
    r"|CSV column .+, record \d+: cannot convert to (Int64|Float64|Boolean): .+"
    r"|CSV header: duplicate column name .+"
    r"|schema columns missing from CSV header: .+"
    r"|CSV record \d+: expected \d+ fields, found \d+",
    re.DOTALL,
)


@given(CSV_BYTES, SCHEMAS, st.lists(st.sampled_from(["", "a", "nan"]), max_size=2))
def test_arbitrary_bytes_give_a_frame_or_documented_error(
    data: bytes, schema: dict[str, DType] | None, null_values: list[str]
) -> None:
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as error:
        invalid_byte: int | None = error.start
    else:
        invalid_byte = None
    with TemporaryDirectory() as directory:
        path = Path(directory, "data.csv")
        path.write_bytes(data)
        try:
            df = mf.read_csv(path, schema=schema, null_values=null_values)
        except (ComputeError, SchemaError, ShapeError) as failure:
            message = str(failure)
            if invalid_byte is not None:
                assert type(failure) is ComputeError
                assert message == f"CSV input: invalid UTF-8 at byte {invalid_byte}"
            else:
                assert DOCUMENTED_TEXT_ERRORS.fullmatch(message), message
            return
    assert invalid_byte is None
    assert len(df.columns) == len(set(df.columns)) == df.width
    assert_frame_consistent(df)
    for name, dtype in df.schema.items():
        assert schema is None or name not in schema or dtype is schema[name]
