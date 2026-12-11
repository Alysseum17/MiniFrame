import os
import subprocess
import sys
import tracemalloc
from collections.abc import Buffer, Callable, Iterator
from errno import EACCES, EBADF, EEXIST, EIO, ENOENT, ENOSPC
from io import BufferedReader, BufferedWriter, BytesIO, FileIO
from pathlib import Path
from stat import S_IMODE
from struct import calcsize, pack, pack_into, unpack, unpack_from
from time import process_time
from typing import BinaryIO, Literal, cast
from zlib import crc32

import pytest
from helpers import (
    assert_fails,
    assert_frame_storage_matches,
    column_of,
    corrupt_int64_null_placeholder,
)
from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import frames

import miniframe as mf
from miniframe.column import Column
from miniframe.io import _atomic, mf_format

GOLDEN = bytes.fromhex(
    "4d463100 0100 03000000 01000000 0100 62 03 01"
    "3f00000000000000 0100000000000000 021b68a2"
    "4000000000000000 0100000000000000 1bdf05a5"
    "127e2d63 05 01 4d463100"
)

MAGIC_SIZE = len(b"MF1\0")
U16_SIZE = calcsize("<H")
U32_SIZE = calcsize("<I")
U64_SIZE = calcsize("<Q")
DESCRIPTOR_SIZE = calcsize("<QQI")
VERSION_OFFSET = MAGIC_SIZE
HEIGHT_OFFSET = VERSION_OFFSET + U16_SIZE
WIDTH_OFFSET = HEIGHT_OFFSET + U32_SIZE
PREFIX_SIZE = WIDTH_OFFSET + U32_SIZE
NAME_OFFSET = PREFIX_SIZE + U16_SIZE
GOLDEN_TAG_OFFSET = NAME_OFFSET + len(b"b")
GOLDEN_FLAG_OFFSET = GOLDEN_TAG_OFFSET + 1
GOLDEN_VALIDITY_DESCRIPTOR = GOLDEN_FLAG_OFFSET + 1
GOLDEN_VALUES_DESCRIPTOR = GOLDEN_VALIDITY_DESCRIPTOR + DESCRIPTOR_SIZE
GOLDEN_HEADER_CRC = GOLDEN_VALUES_DESCRIPTOR + DESCRIPTOR_SIZE
GOLDEN_VALIDITY = GOLDEN_HEADER_CRC + U32_SIZE
GOLDEN_VALUES = GOLDEN_VALIDITY + 1
GOLDEN_FOOTER = GOLDEN_VALUES + 1

type WireColumn = tuple[bytes, int, int, list[bytes]]


def wire(rows: int, columns: list[WireColumn]) -> bytes:
    header = bytearray(pack("<4sHII", b"MF1\0", 1, rows, len(columns)))
    slots = []
    for name, tag, flag, buffers in columns:
        header.extend(pack("<H", len(name)) + name + bytes([tag, flag]))
        for buffer in buffers:
            slots.append((len(header), buffer))
            header.extend(bytes(DESCRIPTOR_SIZE))
    payload = bytearray()
    for slot, buffer in slots:
        pack_into(
            "<QQI", header, slot, len(header) + U32_SIZE + len(payload), len(buffer), crc32(buffer)
        )
        payload.extend(buffer)
    return bytes(header) + pack("<I", crc32(header)) + payload + b"MF1\0"


def rejected(data: bytes | bytearray, message: str | None = None) -> None:
    with pytest.raises(mf.CorruptedFileError) as error:
        mf_format._decode_mf(BytesIO(data), len(data))
    if message is not None:
        assert str(error.value) == message


def test_golden_file_reads_as_nullable_boolean(tmp_path: Path) -> None:
    path = tmp_path / "golden.mf"
    path.write_bytes(GOLDEN)
    assert_frame_storage_matches(mf.read_mf(str(path)), mf.DataFrame({"b": [True, None, False]}))


def test_writer_reproduces_the_golden_file(tmp_path: Path) -> None:
    path = tmp_path / "golden.mf"
    mf.write_mf(mf.DataFrame({"b": [True, None, False]}), str(path))
    assert path.read_bytes() == GOLDEN


@pytest.mark.parametrize("height", [8, 16], ids=["one-byte", "two-bytes"])
def test_bitmaps_that_fill_their_last_byte_roundtrip(tmp_path: Path, height: int) -> None:
    flags = [i % 3 != 1 for i in range(height)]
    original = mf.DataFrame(
        {
            "b": [None if i == height - 1 else flag for i, flag in enumerate(flags)],
            "f": flags,
            "i": [None if i == 0 else i for i in range(height)],
        }
    )
    path = tmp_path / "full-bytes.mf"
    mf.write_mf(original, path)
    assert_frame_storage_matches(mf.read_mf(path), original)


@pytest.mark.parametrize("height", [0, 2], ids=["empty", "nonempty"])
@pytest.mark.parametrize("alongside", [False, True], ids=["only-name", "with-named-column"])
def test_mf1_roundtrips_empty_column_names(tmp_path: Path, height: int, alongside: bool) -> None:
    source = mf.DataFrame({"x": range(height)}, schema={"x": mf.Int64})
    original = (
        source.select(mf.col("x").alias(""), mf.col("x")) if alongside else source.rename({"x": ""})
    )
    path = tmp_path / "empty-name.mf"
    mf.write_mf(original, path)
    raw = path.read_bytes()
    (name_length,) = unpack_from("<H", raw, PREFIX_SIZE)
    assert name_length == 0
    assert_frame_storage_matches(mf.read_mf(path), original)
    assert_frame_storage_matches(mf_format._decode_mf(BytesIO(raw), len(raw)), original)


def test_schema_descriptors_and_physical_bytes(tmp_path: Path) -> None:
    nan_bits = 0xFFF8000000000042
    df = mf.DataFrame(
        {
            "識": [None, "", "123456789"],
            "i": [-(2**63), None, 2**63 - 1],
            "f": [-0.0, unpack("<d", pack("<Q", nan_bits))[0], float("inf")],
            "b": [False, None, True],
            "c": ["猫", "", "猫"],
        },
        schema={"c": mf.Categorical},
    )
    expected = [
        ("識", 4, 1, [b"\x06", pack("<4i", 0, 0, 0, 9), b"123456789"]),
        ("i", 1, 1, [b"\x05", pack("<3q", -(2**63), 0, 2**63 - 1)]),
        ("f", 2, 0, [pack("<3Q", 1 << 63, nan_bits, 0x7FF0000000000000)]),
        ("b", 3, 1, [b"\x05", b"\x04"]),
        ("c", 5, 0, [pack("<3i", 0, 1, 0), pack("<II", 2, 3) + "猫".encode() + pack("<I", 0)]),
    ]
    path = tmp_path / "mixed"
    mf.write_mf(df, path)
    raw = path.read_bytes()
    cursor = BytesIO(raw)
    assert unpack("<4sHII", cursor.read(PREFIX_SIZE)) == (b"MF1\0", 1, 3, 5)
    descriptors = []
    for name, tag, null_flag, buffers in expected:
        size = unpack("<H", cursor.read(2))[0]
        assert cursor.read(size) == name.encode()
        assert unpack("<BB", cursor.read(2)) == (tag, null_flag)
        for buffer in buffers:
            descriptors.append((*unpack("<QQI", cursor.read(DESCRIPTOR_SIZE)), buffer))
    header_crc = crc32(raw[: cursor.tell()])
    assert unpack("<I", cursor.read(4)) == (header_crc,)
    for offset, length, checksum, buffer in descriptors:
        assert (offset, length, checksum) == (cursor.tell(), len(buffer), crc32(buffer))
        assert cursor.read(length) == buffer
        if buffer == b"123456789":
            assert checksum == 0xCBF43926
    assert cursor.read() == b"MF1\0"
    assert_frame_storage_matches(mf.read_mf(path), df)


@pytest.mark.parametrize("shape", [(0, 0), (0, 3), (0, 5), (5, 0), (9, 5)])
def test_empty_shapes_and_all_null_columns(tmp_path: Path, shape: tuple[int, int]) -> None:
    height, width = shape
    schema = {dtype.value: dtype for dtype in list(mf.DType)[:width]}
    df = (
        mf.DataFrame({name: [None] * height for name in schema}, schema=schema)
        if width
        else mf.DataFrame({"x": range(height)}, schema={"x": mf.Int64}).drop("x")
    )
    path = tmp_path / "empty"
    mf.write_mf(df, path)
    assert df.shape == shape
    assert_frame_storage_matches(mf.read_mf(path), df)


def test_long_strings_bitmaps_and_float_bits(tmp_path: Path) -> None:
    bits = [
        0,
        1 << 63,
        0xFFF0000000000000,
        0x7FF0000000000000,
        0x7FF0000000000001,
        0x7FF80000000000FF,
    ]
    values = [unpack("<d", pack("<Q", bit))[0] for bit in bits] + [None]
    long_text = '🙂,\n"Київ\x00' * 10_000
    df = mf.DataFrame(
        {
            "float": values * 37,
            "bool": [None if i % 17 == 0 else i % 3 == 1 for i in range(259)],
            "text": [long_text, "", None] + ["á"] * 256,
        }
    )
    path = tmp_path / "long"
    mf.write_mf(df, path)
    assert_frame_storage_matches(mf.read_mf(path), df)


def test_sliced_category_dictionaries_stay_independent(tmp_path: Path) -> None:
    df = mf.DataFrame(
        {"left": ["unused", "x", "y", None, "x"], "right": ["y", "x", "y", None, "x"]},
        schema=dict.fromkeys(["left", "right"], mf.Categorical),
    ).tail(4)
    path = tmp_path / "cats"
    for original in [df, df.head(0)]:
        mf.write_mf(original, path)
        restored = mf.read_mf(path)
        assert_frame_storage_matches(restored, original)
        assert column_of(restored["left"]).categorical_storage().dictionary == ("unused", "x", "y")
        assert column_of(restored["right"]).categorical_storage().dictionary == ("y", "x")


def test_every_prefix_and_byte_replacement() -> None:
    """Reject every truncation and single-byte change with the original checksums."""
    for original in (GOLDEN, wire(5, []), wire(0, [(b"s", 4, 0, [bytes(4), b""])])):
        for stop in range(len(original)):
            rejected(original[:stop])
    for offset, initial in enumerate(GOLDEN):
        sample = bytearray(GOLDEN)
        for replacement in range(256):
            if replacement != initial:
                sample[offset] = replacement
                rejected(sample)


def changed_header(offset: int, replacement: bytes) -> bytes:
    sample = bytearray(GOLDEN)
    sample[offset : offset + len(replacement)] = replacement
    pack_into("<I", sample, GOLDEN_HEADER_CRC, crc32(sample[:GOLDEN_HEADER_CRC]))
    return bytes(sample)


@pytest.mark.parametrize(
    ("offset", "replacement", "message"),
    [
        (0, b"X", "Invalid MF1 magic"),
        (VERSION_OFFSET, pack("<H", 2), "Unsupported MF1 version 2"),
        (HEIGHT_OFFSET, pack("<I", 2**32 - 1), "MF1 dimension limits exceeded"),
        (WIDTH_OFFSET, pack("<I", 2**32 - 1), "MF1 dimension limits exceeded"),
        (PREFIX_SIZE, b"\xff\xff", "Truncated MF1 header"),
        (NAME_OFFSET, b"\xff", "Column name: invalid UTF-8"),
        (GOLDEN_TAG_OFFSET, b"\xff", "Column 'b': unknown MF1 dtype tag 255"),
        (GOLDEN_FLAG_OFFSET, b"\x02", "Column 'b': invalid null flag"),
        (
            GOLDEN_VALIDITY_DESCRIPTOR,
            pack("<Q", GOLDEN_FLAG_OFFSET),
            "Column 'b': invalid buffer bounds",
        ),
        (GOLDEN_VALIDITY_DESCRIPTOR, pack("<Q", 2**64 - 1), "Column 'b': invalid buffer bounds"),
        (
            GOLDEN_VALIDITY_DESCRIPTOR + U64_SIZE,
            pack("<Q", 2**64 - 1),
            "Column 'b': invalid buffer bounds",
        ),
        (
            GOLDEN_VALIDITY_DESCRIPTOR + U64_SIZE,
            pack("<Q", 0),
            "Column 'b': incorrect buffer length",
        ),
        (
            GOLDEN_VALUES_DESCRIPTOR,
            pack("<Q", GOLDEN_VALIDITY),
            "Column 'b': invalid buffer bounds",
        ),
        (GOLDEN_VALUES_DESCRIPTOR, pack("<Q", GOLDEN_FOOTER), "Column 'b': invalid buffer bounds"),
        (GOLDEN_VALUES_DESCRIPTOR + U64_SIZE, pack("<Q", 2), "Column 'b': invalid buffer bounds"),
    ],
)
def test_header_structure(offset: int, replacement: bytes, message: str) -> None:
    rejected(changed_header(offset, replacement), message)


GOLDEN_FLIP_CASES: list[tuple[str, int, str]] = [
    ("header-crc", GOLDEN_HEADER_CRC, "Header CRC mismatch"),
    ("values-crc", GOLDEN_VALUES, "Column 'b': buffer CRC mismatch"),
    ("validity-crc", GOLDEN_VALIDITY, "Column 'b': buffer CRC mismatch"),
    ("trailing-magic", GOLDEN_FOOTER + 1, "Invalid MF1 trailing magic"),
]
GOLDEN_EXTENSION_CASES: list[tuple[str, bytes]] = [
    ("past-footer", GOLDEN + b"!"),
    ("before-footer", GOLDEN[:-MAGIC_SIZE] + b"!" + GOLDEN[-MAGIC_SIZE:]),
]
GOLDEN_FLIPS = [
    pytest.param(offset, message, id=name) for name, offset, message in GOLDEN_FLIP_CASES
]
GOLDEN_EXTENSIONS = [pytest.param(extended, id=name) for name, extended in GOLDEN_EXTENSION_CASES]


def flipped(offset: int) -> bytes:
    sample = bytearray(GOLDEN)
    sample[offset] ^= 1
    return bytes(sample)


def empty_buffer_with_bad_crc() -> bytes:
    """An empty buffer whose stored CRC is 1, under a header CRC that is correct."""
    empty = bytearray(wire(0, [(b"i", 1, 0, [b""])]))
    descriptor = NAME_OFFSET + len(b"i") + 2
    buffer_crc = descriptor + 2 * U64_SIZE
    header_crc = descriptor + DESCRIPTOR_SIZE
    pack_into("<I", empty, buffer_crc, 1)
    pack_into("<I", empty, header_crc, crc32(empty[:header_crc]))
    return bytes(empty)


@pytest.mark.parametrize(("offset", "message"), GOLDEN_FLIPS)
def test_corrupted_golden_file_checks(offset: int, message: str) -> None:
    rejected(flipped(offset), message)


@pytest.mark.parametrize("extended", GOLDEN_EXTENSIONS)
def test_extra_bytes_outside_declared_buffers(extended: bytes) -> None:
    rejected(extended, "Unexpected MF1 payload size")


def test_empty_buffer_still_requires_valid_crc() -> None:
    rejected(empty_buffer_with_bad_crc(), "Column 'i': buffer CRC mismatch")


@pytest.mark.parametrize(
    ("sample", "message"),
    [
        *(
            pytest.param(flipped(offset), message, id=name)
            for name, offset, message in GOLDEN_FLIP_CASES
        ),
        *(
            pytest.param(extended, "Unexpected MF1 payload size", id=name)
            for name, extended in GOLDEN_EXTENSION_CASES
        ),
        pytest.param(empty_buffer_with_bad_crc(), "Column 'i': buffer CRC mismatch", id="empty"),
    ],
)
def test_public_reader_rejects_checksum_footer_and_size_corruption(
    tmp_path: Path, sample: bytes, message: str
) -> None:
    path = tmp_path / "corrupted.mf"
    path.write_bytes(sample)
    with pytest.raises(mf.CorruptedFileError) as error:
        mf.read_mf(path)
    assert str(error.value) == message
    assert path.read_bytes() == sample


@pytest.mark.parametrize(
    ("columns", "message"),
    [
        pytest.param(
            [(b"", 1, 0, [b""])] * 2, "Duplicate MF1 column name: ''", id="duplicate-empty"
        ),
        ([(b"n", 1, 0, [b""])] * 2, "Duplicate MF1 column name: 'n'"),
        ([(b"b", 3, 1, [b"", b""])], "Column 'b': redundant validity bitmap"),
        ([(b"b", 3, 1, [b""])], "Truncated MF1 header"),
    ],
)
def test_schema_corruption(columns: list[WireColumn], message: str) -> None:
    rejected(wire(0, columns), message)


@pytest.mark.parametrize(
    ("tag", "flag", "buffers", "reason"),
    [
        (1, 0, [bytes(15)], "incorrect buffer length"),
        (2, 0, [bytes(17)], "incorrect buffer length"),
        (3, 0, [b""], "incorrect buffer length"),
        (3, 0, [b"\x80"], "nonzero bitmap padding"),
        (3, 1, [b"\x83", b"\x01"], "nonzero bitmap padding"),
        (3, 1, [b"\x03", b"\x01"], "redundant validity bitmap"),
        (3, 1, [b"\x01", b"\x03"], "nonzero value at a null position"),
        (1, 1, [b"\x01", pack("<2q", 5, -1)], "nonzero value at a null position"),
        (2, 1, [b"\x01", pack("<2d", 2.0, -0.0)], "negative zero at a null position"),
        (2, 1, [b"\x01", pack("<2d", 2.0, float("nan"))], "nonzero value at a null position"),
        (4, 0, [bytes(8), b""], "incorrect buffer length"),
        (4, 0, [pack("<3i", 1, 1, 2), b"ab"], "first string offset must be zero"),
        (4, 0, [pack("<3i", 0, -1, 2), b"ab"], "string offset out of order or out of bounds"),
        (4, 0, [pack("<3i", 0, 3, 2), b"ab"], "string offset out of order or out of bounds"),
        (4, 0, [pack("<3i", 0, 1, 1), b"ab"], "final string offset differs from byte count"),
        (4, 0, [pack("<3i", 0, 1, 2), "é".encode()], "invalid UTF-8 at position 0"),
        (4, 1, [b"\x01", pack("<3i", 0, 1, 2), b"ab"], "nonempty string at a null position"),
        (5, 0, [bytes(4), bytes(4)], "incorrect buffer length"),
        (5, 0, [pack("<2i", -1, 0), pack("<II", 1, 0)], "categorical code out of range"),
        (5, 0, [pack("<2i", 0, 1), pack("<II", 1, 0)], "categorical code out of range"),
        (5, 1, [b"\x01", pack("<2i", 0, 1), pack("<II", 1, 0)], "nonzero code at a null position"),
        (5, 0, [bytes(8), pack("<III", 2, 0, 0)], "duplicate dictionary entry"),
    ],
)
@pytest.mark.parametrize("debug", [True, False], ids=["debug", "production"])
def test_checksum_valid_storage_corruption(
    monkeypatch: pytest.MonkeyPatch,
    tag: int,
    flag: int,
    buffers: list[bytes],
    reason: str,
    debug: bool,
) -> None:
    monkeypatch.setattr("miniframe.column.DEBUG_INVARIANTS", debug)
    rejected(wire(2, [(b"x", tag, flag, buffers)]), f"Column 'x': {reason}")


@pytest.mark.parametrize(
    ("dictionary", "reason"),
    [
        (b"\x01", "missing entry count"),
        (pack("<I", 2**32 - 1), "invalid entry count"),
        (pack("<II", 2, 0), "invalid entry count"),
        (pack("<II", 1, 2**32 - 1), "invalid entry length"),
        (pack("<II", 1, 5) + b"abc", "invalid entry length"),
        (pack("<II", 2, 4) + b"text", "missing entry length"),
        (pack("<II", 1, 1) + b"\xff", "invalid UTF-8"),
        (pack("<I", 0) + b"!", "trailing bytes"),
    ],
)
def test_malformed_bounded_dictionary(dictionary: bytes, reason: str) -> None:
    rejected(
        wire(0, [(b"x", 5, 0, [b"", dictionary])]),
        f"Column 'x' dictionary: {reason}",
    )


def extreme_claims() -> list[tuple[bytes, str]]:
    return [
        (wire(8_388_608, [(b"i", 1, 0, [b""])]), "Column 'i': incorrect buffer length"),
        (
            wire(8_388_608, [(bytes([65 + n]), 1, 0, [b""]) for n in range(5)]),
            "MF1 dimension limits exceeded",
        ),
        (
            changed_header(GOLDEN_VALIDITY_DESCRIPTOR, pack("<Q", (1 << 64) - 4)),
            "Column 'b': invalid buffer bounds",
        ),
        (
            changed_header(GOLDEN_VALIDITY_DESCRIPTOR + U64_SIZE, pack("<Q", (1 << 64) - 1)),
            "Column 'b': invalid buffer bounds",
        ),
        (
            wire(0, [(b"c", 5, 0, [b"", pack("<I", 4_000_000_000)])]),
            "Column 'c' dictionary: invalid entry count",
        ),
    ]


def test_tiny_files_with_extreme_claims_have_bounded_allocation() -> None:
    for sample, reason in extreme_claims():
        tracemalloc.start()
        try:
            rejected(sample, reason)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert peak < 1024 * 1024


def test_tiny_files_with_extreme_claims_are_rejected_using_little_cpu_time() -> None:
    for sample, reason in extreme_claims():
        start = process_time()
        rejected(sample, reason)
        assert process_time() - start < 0.25


def test_oversized_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "oversized"
    size = (128 << 20) + 1
    with path.open("wb") as stream:
        stream.truncate(size)
    with pytest.raises(mf.CorruptedFileError, match="^Invalid MF1 file size$"):
        mf.read_mf(path)
    with pytest.raises(mf.CorruptedFileError, match="^Invalid MF1 file size$"):
        mf_format._decode_mf(BytesIO(GOLDEN), size)


def test_name_and_dimension_boundaries(tmp_path: Path) -> None:
    path = tmp_path / "limits"
    limit_name = "猫" * 21845
    for original in [
        mf.DataFrame(schema={limit_name: mf.Boolean}),
        mf.DataFrame._from_columns({}, 8_388_608),
    ]:
        mf.write_mf(original, path)
        assert_frame_storage_matches(mf.read_mf(path), original)
    for invalid, message in [
        (
            mf.DataFrame(schema={limit_name + "x": mf.Boolean}),
            "MF1 column name must occupy 0 to 65535 UTF-8 bytes",
        ),
        (mf.DataFrame(schema={"\ud800": mf.Int64}), "Column name: invalid UTF-8 text"),
        (
            mf.DataFrame({"cat": ["\ud800"]}, schema={"cat": mf.Categorical}),
            "Column 'cat' dictionary: invalid UTF-8 text",
        ),
        (mf.DataFrame._from_columns({}, 8_388_609), "DataFrame exceeds MF1 dimension limits"),
        (
            mf.DataFrame(schema={str(i): mf.Boolean for i in range(4097)}),
            "DataFrame exceeds MF1 dimension limits",
        ),
    ]:
        path.write_bytes(GOLDEN)
        with pytest.raises(mf.SchemaError) as caught:
            mf.write_mf(invalid, path)
        assert str(caught.value) == message
        assert path.read_bytes() == GOLDEN


@pytest.mark.parametrize(
    ("limit", "maximum", "column", "message"),
    [
        ("_MAX_BUFFER", 7, mf.Series("i", [1]), "Column 'i': MF1 buffer limit exceeded"),
        (
            "_MAX_BUFFER",
            8,
            mf.Series("c", ["a"], mf.Categorical),
            "Column 'c': dictionary exceeds MF1 buffer limit",
        ),
        ("_MAX_FILE", 49, mf.Series("i", [1]), "MF1 file size limit exceeded"),
        (
            "_MAX_ENTRIES",
            1,
            mf.Series("c", ["a", "b"], mf.Categorical),
            "MF1 dictionary entry limit exceeded",
        ),
    ],
)
def test_symmetric_size_limits(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    limit: str,
    maximum: int,
    column: mf.Series,
    message: str,
) -> None:
    df = mf.DataFrame.from_series([column])
    path = tmp_path / "limit"
    mf.write_mf(df, path)
    original = path.read_bytes()
    monkeypatch.setattr(mf_format, limit, maximum)
    with pytest.raises(mf.SchemaError) as exc:
        mf.write_mf(df, path)
    assert str(exc.value) == message
    assert path.read_bytes() == original
    with pytest.raises(mf.CorruptedFileError):
        mf.read_mf(path)


def test_dictionary_budget_spans_columns(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "cats"
    df = mf.DataFrame(
        {"a": ["same"], "b": ["same"]}, schema={"a": mf.Categorical, "b": mf.Categorical}
    )
    mf.write_mf(df, path)
    monkeypatch.setattr(mf_format, "_MAX_ENTRIES", 1)
    with pytest.raises(mf.CorruptedFileError) as exc:
        mf.read_mf(path)
    assert str(exc.value) == "Column 'b' dictionary: invalid entry count"
    assert_fails(
        lambda: mf.write_mf(df, path), mf.SchemaError, "MF1 dictionary entry limit exceeded", df
    )


def assert_limit_boundary(
    path: Path,
    monkeypatch: pytest.MonkeyPatch,
    limit: str,
    maximum: int,
    accepted: mf.DataFrame,
    over_limit: mf.DataFrame,
    writer_message: str,
    decoder_message: str,
) -> tuple[bytes, bytes]:
    with monkeypatch.context() as relaxed:
        relaxed.setattr(mf_format, limit, maximum + 2)
        mf.write_mf(over_limit, path)
    oversized = path.read_bytes()
    monkeypatch.setattr(mf_format, limit, maximum)
    mf.write_mf(accepted, path)
    canonical = path.read_bytes()
    assert_frame_storage_matches(mf_format._decode_mf(BytesIO(canonical), len(canonical)), accepted)
    with pytest.raises(mf.SchemaError) as error:
        mf.write_mf(over_limit, path)
    assert str(error.value) == writer_message
    assert path.read_bytes() == canonical
    rejected(oversized, decoder_message)
    return canonical, oversized


@pytest.mark.parametrize(
    ("limit", "maximum", "accepted_shape", "rejected_shape"),
    [
        pytest.param("_MAX_ROWS", 3, (3, 0), (4, 0), id="rows"),
        pytest.param("_MAX_COLUMNS", 4096, (0, 4096), (0, 4097), id="columns"),
        pytest.param("_MAX_CELLS", 4, (2, 2), (1, 5), id="cells"),
    ],
)
def test_inclusive_shape_limits(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    limit: str,
    maximum: int,
    accepted_shape: tuple[int, int],
    rejected_shape: tuple[int, int],
) -> None:
    def frame(shape: tuple[int, int]) -> mf.DataFrame:
        height, width = shape
        columns = {str(i): Column([False] * height, mf.Boolean) for i in range(width)}
        return mf.DataFrame._from_columns(columns, height)

    assert_limit_boundary(
        tmp_path / "shapes",
        monkeypatch,
        limit,
        maximum,
        frame(accepted_shape),
        frame(rejected_shape),
        "DataFrame exceeds MF1 dimension limits",
        "MF1 dimension limits exceeded",
    )


@pytest.mark.parametrize("dtype", [mf.String, mf.Categorical], ids=["utf8", "dictionary"])
def test_inclusive_buffer_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dtype: mf.DType
) -> None:
    if dtype is mf.String:
        maximum_text, extra_text = "123456789", "1234567890"
        tag = 4
        prefix = pack("<2i", 0, len(maximum_text))
        payload, oversized_payload = maximum_text.encode(), extra_text.encode()
        message = "Column 's': MF1 buffer limit exceeded"
    else:
        maximum_text, extra_text = "a", "ab"
        tag = 5
        prefix = pack("<i", 0)
        payload = pack("<II", 1, 1) + maximum_text.encode()
        oversized_payload = pack("<II", 1, 2) + extra_text.encode()
        message = "Column 's': dictionary exceeds MF1 buffer limit"
    canonical, oversized = assert_limit_boundary(
        tmp_path / "buffers",
        monkeypatch,
        "_MAX_BUFFER",
        9,
        mf.DataFrame({"s": [maximum_text]}, schema={"s": dtype}),
        mf.DataFrame({"s": [extra_text]}, schema={"s": dtype}),
        message,
        "Column 's': invalid buffer bounds",
    )
    large_prefix = pack("<2i", 0, len(extra_text)) if dtype is mf.String else prefix
    assert canonical == wire(1, [(b"s", tag, 0, [prefix, payload])])
    assert oversized == wire(1, [(b"s", tag, 0, [large_prefix, oversized_payload])])
    assert (len(payload), len(oversized_payload)) == (9, 10)


def test_inclusive_dictionary_entry_limit_is_cumulative(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    schema = {"a": mf.Categorical, "b": mf.Categorical}
    accepted = mf.DataFrame({"a": ["", None], "b": ["", None]}, schema=schema)
    over_limit = mf.DataFrame({"a": ["", None], "b": ["", "x"]}, schema=schema)
    assert_limit_boundary(
        tmp_path / "dictionaries",
        monkeypatch,
        "_MAX_ENTRIES",
        2,
        accepted,
        over_limit,
        "MF1 dictionary entry limit exceeded",
        "Column 'b' dictionary: invalid entry count",
    )


def test_inclusive_file_limit_counts_all_columns_and_buffers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    accepted = mf.DataFrame({"a": [1, None], "b": ["xx", None]})
    over_limit = mf.DataFrame({"a": [1, None], "b": ["xxx", None]})
    canonical, oversized = assert_limit_boundary(
        tmp_path / "cumulative",
        monkeypatch,
        "_MAX_FILE",
        164,
        accepted,
        over_limit,
        "MF1 file size limit exceeded",
        "Invalid MF1 file size",
    )
    integer = (b"a", 1, 1, [b"\x01", pack("<2q", 1, 0)])
    assert canonical == wire(2, [integer, (b"b", 4, 1, [b"\x01", pack("<3i", 0, 2, 2), b"xx"])])
    assert oversized == wire(2, [integer, (b"b", 4, 1, [b"\x01", pack("<3i", 0, 3, 3), b"xxx"])])
    assert (len(canonical), len(oversized)) == (164, 165)


def test_rejected_frames_preserve_destination(tmp_path: Path) -> None:
    path = tmp_path / "dest"
    path.write_bytes(GOLDEN)
    invalid = mf.DataFrame({"x": [1, None]})
    corrupt_int64_null_placeholder(invalid, "x", 1)
    with pytest.raises(mf.SchemaError) as exc:
        mf.write_mf(invalid, path)
    assert isinstance(exc.value.__cause__, mf.InvariantViolation)
    assert str(exc.value) == "Column 'x': nonzero value at a null position"
    with pytest.raises(mf.SchemaError, match="^Column 'x': length differs from frame height$"):
        mf.write_mf(mf.DataFrame._from_columns(invalid._columns, 3), path)
    with pytest.raises(TypeError, match="^df must be a DataFrame$"):
        mf.write_mf(cast(mf.DataFrame, None), path)
    assert path.read_bytes() == GOLDEN
    assert list(tmp_path.iterdir()) == [path]


def test_failed_replace_preserves_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "dest"
    path.write_bytes(GOLDEN)

    def fail_replace(temporary: Path, destination: str) -> None:
        assert Path(temporary).parent == tmp_path
        assert mf.read_mf(temporary).shape == (0, 0)
        assert destination == os.fspath(path)
        raise OSError("simulated filesystem failure")

    monkeypatch.setattr(mf_format.os, "replace", fail_replace)
    with pytest.raises(OSError, match="^simulated filesystem failure$"):
        mf.write_mf(mf.DataFrame(), path)
    assert path.read_bytes() == GOLDEN
    assert list(tmp_path.iterdir()) == [path]


def test_truncation_after_size_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "shrinking"
    path.write_bytes(GOLDEN)
    stat_fd = os.fstat

    def truncate_after_stat(fd: int) -> os.stat_result:
        result = stat_fd(fd)
        with path.open("r+b") as changing:
            changing.truncate(7)
        return result

    monkeypatch.setattr(os, "fstat", truncate_after_stat)
    with pytest.raises(mf.CorruptedFileError) as exc:
        mf.read_mf(path)
    assert str(exc.value) == "Truncated MF1 header"


def test_missing_mf_file(tmp_path: Path) -> None:
    path = tmp_path / "absent"
    with pytest.raises(FileNotFoundError) as exc:
        mf.read_mf(path)
    assert (exc.value.errno, exc.value.filename) == (ENOENT, str(path))


def test_read_permission_error_propagates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "inaccessible"
    denied = PermissionError(EACCES, "permission denied by test", str(path))

    def deny(filename: str, mode: str) -> BufferedReader:
        assert (filename, mode) == (str(path), "rb")
        raise denied

    monkeypatch.setattr(mf_format, "open", deny, raising=False)
    with pytest.raises(PermissionError) as exc:
        mf.read_mf(path)
    assert exc.value is denied


def test_read_mf_closes_file_after_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "valid"
    path.write_bytes(GOLDEN)
    opened: list[BinaryIO] = []

    def open_file(filename: str, mode: str) -> BinaryIO:
        assert (filename, mode) == (str(path), "rb")
        stream = open(filename, "rb")
        opened.append(stream)
        return stream

    monkeypatch.setattr(mf_format, "open", open_file, raising=False)
    assert mf.read_mf(path).rows() == [(True,), (None,), (False,)]
    (stream,) = opened
    assert stream.closed


@pytest.mark.parametrize("operation", ["stat", "read"])
def test_read_mf_propagates_io_failure_and_closes_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    path = tmp_path / "unreadable"
    path.write_bytes(GOLDEN)
    failure = OSError(EIO, "simulated I/O failure", str(path))

    class FailingFile(BufferedReader):
        def read(self, size: int | None = -1) -> bytes:
            raise failure

    def fail_stat(fd: int) -> os.stat_result:
        assert fd == stream.fileno()
        raise failure

    reader_type = BufferedReader if operation == "stat" else FailingFile
    with reader_type(FileIO(path, "rb")) as stream:
        with monkeypatch.context() as patch:
            if operation == "stat":
                patch.setattr(mf_format.os, "fstat", fail_stat)
            patch.setattr(mf_format, "open", lambda filename, mode: stream, raising=False)
            with pytest.raises(OSError) as exc:
                mf.read_mf(path)
        assert exc.value is failure
        assert stream.closed


class BytePath:
    def __fspath__(self) -> bytes:
        return b"valid.mf"


@pytest.mark.parametrize(
    "invalid", [b"valid.mf", BytePath(), None], ids=["bytes", "byte-path", "none"]
)
def test_mf_rejects_invalid_path_types(invalid: object) -> None:
    path = cast("str | os.PathLike[str]", invalid)
    message = "^path must be a str or an os.PathLike returning str$"
    with pytest.raises(TypeError, match=message):
        mf.read_mf(path)
    with pytest.raises(TypeError, match=message):
        mf.write_mf(mf.DataFrame(), path)


def test_mf_rejects_file_descriptor_without_closing_it(tmp_path: Path) -> None:
    file = tmp_path / "descriptor"
    file.write_bytes(GOLDEN)
    with file.open("rb") as stream:
        descriptor = cast("str | os.PathLike[str]", stream.fileno())
        message = "^path must be a str or an os.PathLike returning str$"
        with pytest.raises(TypeError, match=message):
            mf.read_mf(descriptor)
        with pytest.raises(TypeError, match=message):
            mf.write_mf(mf.DataFrame(), descriptor)
        assert stream.read() == GOLDEN


@pytest.mark.parametrize(
    ("data", "message"),
    [
        pytest.param(b"", "Invalid MF1 file size", id="empty"),
        pytest.param(
            changed_header(VERSION_OFFSET, pack("<H", 2)),
            "Unsupported MF1 version 2",
            id="header",
        ),
        pytest.param(
            wire(1, [(b"x", 1, 0, [b""])]),
            "Column 'x': incorrect buffer length",
            id="layout",
        ),
        pytest.param(
            wire(2, [(b"x", 1, 1, [bytes([1]), pack("<2q", 5, -1)])]),
            "Column 'x': nonzero value at a null position",
            id="physical-storage",
        ),
    ],
)
def test_file_and_stream_report_same_corruption(tmp_path: Path, data: bytes, message: str) -> None:
    path = tmp_path / "invalid"
    path.write_bytes(data)
    rejected(data, message)
    with pytest.raises(mf.CorruptedFileError) as error:
        mf.read_mf(path)
    assert str(error.value) == message


def test_decoder_leaves_successful_stream_open() -> None:
    with BytesIO(GOLDEN) as stream:
        assert mf_format._decode_mf(stream, len(GOLDEN)).rows() == [(True,), (None,), (False,)]
        stream.seek(0)
        assert stream.read() == GOLDEN


def test_minimum_file_size_is_inclusive() -> None:
    smallest = wire(0, [])
    assert len(smallest) == PREFIX_SIZE + U32_SIZE + MAGIC_SIZE
    assert mf_format._decode_mf(BytesIO(smallest), len(smallest)).shape == (0, 0)
    rejected(smallest[:-1], "Invalid MF1 file size")


@pytest.mark.parametrize(
    "declared",
    [
        pytest.param(4, id="into-checksum"),
        pytest.param(7, id="through-checksum"),
        pytest.param(11, id="to-end-of-file"),
    ],
)
def test_header_cannot_extend_into_its_checksum_or_trailer(declared: int) -> None:
    prefix = pack("<4sHII", b"MF1\0", 1, 0, 1)
    columns = pack("<H", declared) + b"x" + bytes([1, 0])
    data = prefix + columns + pack("<I", crc32(prefix + columns)) + b"MF1\0"
    rejected(data, "Truncated MF1 header")


@pytest.mark.parametrize(
    ("data", "size", "message"),
    [
        pytest.param(GOLDEN, len(GOLDEN) - 1, "Column 'b': invalid buffer bounds", id="too-small"),
        pytest.param(GOLDEN, len(GOLDEN) + 1, "Unexpected MF1 payload size", id="too-large"),
        pytest.param(
            GOLDEN + b"!", len(GOLDEN), "Invalid MF1 trailing magic", id="bytes-after-declared-end"
        ),
    ],
)
def test_decoder_rejects_incorrect_declared_size(data: bytes, size: int, message: str) -> None:
    with BytesIO(data) as stream:
        with pytest.raises(mf.CorruptedFileError) as error:
            mf_format._decode_mf(stream, size)
        assert str(error.value) == message
        assert not stream.closed


def test_decoder_rejects_short_payload_read() -> None:
    class ShortPayload(BytesIO):
        def read(self, size: int | None = -1) -> bytes:
            if self.tell() == GOLDEN_VALUES:
                return b""
            return super().read(size)

    with ShortPayload(GOLDEN) as stream:
        with pytest.raises(mf.CorruptedFileError, match="^Truncated MF1 buffer in column 'b'$"):
            mf_format._decode_mf(stream, len(GOLDEN))
        assert not stream.closed


def test_decoder_propagates_stream_read_error() -> None:
    failure = OSError(EIO, "stream read failed")

    class FailingStream(BytesIO):
        def read(self, size: int | None = -1) -> bytes:
            raise failure

    with FailingStream(GOLDEN) as stream:
        with pytest.raises(OSError) as error:
            mf_format._decode_mf(stream, len(GOLDEN))
        assert error.value is failure
        assert not stream.closed


def test_generated_roundtrips_and_corruption(tmp_path: Path) -> None:
    path, second = tmp_path / "mf", tmp_path / "second"

    @settings(deadline=None)
    @given(frames(), st.data())
    def exercise(original: mf.DataFrame, choices: st.DataObject) -> None:
        mf.write_mf(original, path)
        raw = path.read_bytes()
        restored = mf.read_mf(path)
        assert_frame_storage_matches(restored, original)
        for source in (original, restored):
            mf.write_mf(source, second)
            assert second.read_bytes() == raw
        rejected(raw[: choices.draw(st.integers(0, len(raw) - 1))])
        if original.width:
            desc = NAME_OFFSET + len(original.columns[0].encode()) + 2
            payload = unpack_from("<Q", raw, desc)[0]
            sample = bytearray(raw)
            sample[desc + choices.draw(st.integers(0, U64_SIZE - 1))] ^= choices.draw(
                st.integers(1, 255)
            )
            header_crc = payload - U32_SIZE
            pack_into("<I", sample, header_crc, crc32(sample[:header_crc]))
            rejected(sample)
            footer = len(raw) - MAGIC_SIZE
            if payload < footer:
                sample = bytearray(raw)
                sample[choices.draw(st.integers(payload, footer - 1))] ^= choices.draw(
                    st.integers(1, 255)
                )
                rejected(sample)
        mf.write_mf(original, second)
        assert second.read_bytes() == raw
        assert_frame_storage_matches(restored, original)

    exercise()


def test_generated_mutators() -> None:
    values = bytes(range(64))
    numeric = wire(8, [(b"n", 1, 0, [values])])

    @settings(deadline=None)
    @given(st.integers(0, len(GOLDEN) - 1), st.integers(1, 255))
    def exercise(pos: int, delta: int) -> None:
        replacement = bytes([GOLDEN[pos] ^ delta])
        split = 1 + pos % (len(values) - 1)
        for sample in [
            GOLDEN[:pos] + replacement + GOLDEN[pos:],
            GOLDEN[:pos] + GOLDEN[pos + 1 :],
            GOLDEN[:pos] + replacement + GOLDEN[pos + 1 :],
            GOLDEN[:pos],
            numeric[: -len(values) - MAGIC_SIZE]
            + values[split:]
            + values[:split]
            + numeric[-MAGIC_SIZE:],
            changed_header(GOLDEN_VALIDITY_DESCRIPTOR + U64_SIZE, pack("<Q", (1 << 64) - delta)),
        ]:
            rejected(sample)

    exercise()


def test_arbitrary_bytes_and_checksum_valid_payloads(tmp_path: Path) -> None:
    path = tmp_path / "bytes"

    @settings(deadline=None)
    @given(st.binary(max_size=256), st.integers(0, 9), st.integers(1, 5), st.booleans(), st.data())
    def exercise(raw: bytes, rows: int, tag: int, nullable: bool, choices: st.DataObject) -> None:
        bitmap_size = (rows + 7) // 8
        lengths = {1: 8 * rows, 2: 8 * rows, 3: bitmap_size, 4: 4 * (rows + 1), 5: 4 * rows}
        length = lengths[tag]
        buffers = [choices.draw(st.binary(min_size=length, max_size=length))]
        if nullable:
            buffers.insert(0, choices.draw(st.binary(min_size=bitmap_size, max_size=bitmap_size)))
        if tag >= 4:
            buffers.append(raw)
        for sample in [raw, wire(rows, [(b"x", tag, int(nullable), buffers)])]:
            try:
                df = mf_format._decode_mf(BytesIO(sample), len(sample))
            except mf.CorruptedFileError:
                continue
            mf.write_mf(df, path)
            assert path.read_bytes() == sample

    exercise()


POSIX = pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
OLD = mf.DataFrame({"a": [1, None]})
NEW = mf.DataFrame({"a": [2, 3, None], "s": ["x", None, "Київ"]})
WRITE_SCRIPT = """
import sys
import miniframe as mf
mf.write_mf(mf.DataFrame({"a": [2, 3, None], "s": ["x", None, "Київ"]}), sys.argv[1])
"""


def permissions(path: Path) -> str:
    return oct(S_IMODE(path.stat().st_mode))


def write_in_subprocess(path: Path, umask: int) -> None:
    root = str(Path(mf.__file__).parents[1])
    subprocess.run(
        [sys.executable, "-c", WRITE_SCRIPT, str(path)],
        check=True,
        umask=umask,
        env={**os.environ, "PYTHONPATH": root, "PYTHONUTF8": "1"},
    )


@pytest.fixture
def permission_umask() -> Iterator[None]:
    previous = os.umask(0o022)
    try:
        yield
    finally:
        os.umask(previous)


@POSIX
def test_h3_written_file_gets_ordinary_permissions(tmp_path: Path) -> None:
    path = tmp_path / "frame.mf"
    write_in_subprocess(path, 0o022)
    first = permissions(path)
    path.chmod(0o640)
    write_in_subprocess(path, 0o022)
    assert (first, permissions(path)) == ("0o644", "0o640")


@POSIX
@pytest.mark.parametrize(
    ("umask", "expected"),
    [
        pytest.param(0o022, "0o644", id="022"),
        pytest.param(0o027, "0o640", id="027"),
        pytest.param(0o077, "0o600", id="077"),
    ],
)
def test_new_file_follows_the_umask(tmp_path: Path, umask: int, expected: str) -> None:
    path = tmp_path / "frame.mf"
    write_in_subprocess(path, umask)
    assert permissions(path) == expected
    assert_frame_storage_matches(mf.read_mf(path), NEW)
    assert list(tmp_path.iterdir()) == [path]


@POSIX
@pytest.mark.parametrize(
    ("mode", "umask"),
    [
        pytest.param(0o640, 0o022, id="640-022"),
        pytest.param(0o640, 0o077, id="640-077"),
        pytest.param(0o600, 0o000, id="600-000"),
        pytest.param(0o666, 0o077, id="666-077"),
        pytest.param(0o755, 0o027, id="755-027"),
        pytest.param(0o400, 0o022, id="400-022"),
    ],
)
def test_replacement_keeps_permissions_under_any_umask(
    tmp_path: Path, mode: int, umask: int
) -> None:
    path = tmp_path / "frame.mf"
    mf.write_mf(OLD, path)
    path.chmod(mode)
    write_in_subprocess(path, umask)
    assert permissions(path) == oct(mode)
    # The preserved mode may deny reading, so make the replaced file readable to inspect it.
    path.chmod(0o600)
    assert_frame_storage_matches(mf.read_mf(path), NEW)
    assert list(tmp_path.iterdir()) == [path]


@POSIX
def test_replacing_a_symbolic_link_creates_an_ordinary_file(tmp_path: Path) -> None:
    path, target, ordinary = tmp_path / "frame.mf", tmp_path / "target", tmp_path / "ordinary"
    target.write_bytes(b"target")
    target.chmod(0o600)
    path.symlink_to(target)
    ordinary.write_bytes(b"")
    mf.write_mf(NEW, path)
    assert not path.is_symlink()
    assert permissions(path) == permissions(ordinary)
    assert (target.read_bytes(), permissions(target)) == (b"target", "0o600")
    assert_frame_storage_matches(mf.read_mf(path), NEW)


@POSIX
@pytest.mark.usefixtures("permission_umask")
def test_new_file_matches_an_ordinary_file(tmp_path: Path) -> None:
    path, ordinary = tmp_path / "frame.mf", tmp_path / "ordinary"
    ordinary.write_bytes(b"")
    mf.write_mf(NEW, path)
    assert permissions(path) == permissions(ordinary)
    assert_frame_storage_matches(mf.read_mf(path), NEW)


@POSIX
@pytest.mark.usefixtures("permission_umask")
def test_replacement_is_private_until_its_permissions_are_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "frame.mf"
    mf.write_mf(OLD, path)
    path.chmod(0o604)
    seen = []
    change = os.fchmod

    def observe(descriptor: int, mode: int) -> None:
        temporary = next(item for item in tmp_path.iterdir() if item != path)
        seen.append((oct(S_IMODE(os.fstat(descriptor).st_mode)), oct(mode)))
        assert_frame_storage_matches(mf.read_mf(temporary), NEW)
        assert_frame_storage_matches(mf.read_mf(path), OLD)
        change(descriptor, mode)

    monkeypatch.setattr(mf_format.os, "fchmod", observe)
    mf.write_mf(NEW, path)
    assert seen == [("0o600", "0o604")]
    assert permissions(path) == "0o604"


@POSIX
def test_special_mode_bits_are_not_copied(tmp_path: Path) -> None:
    path = tmp_path / "frame.mf"
    mf.write_mf(OLD, path)
    path.chmod(0o4750)
    mf.write_mf(NEW, path)
    assert permissions(path) == "0o750"


@POSIX
@pytest.mark.parametrize("operation", ["fchmod", "replace"])
def test_failed_replacement_is_undone_and_can_be_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    path = tmp_path / "frame.mf"
    mf.write_mf(OLD, path)
    path.chmod(0o640)
    before = path.read_bytes()
    descriptors = []
    change = os.fchmod

    def record(descriptor: int, mode: int) -> None:
        descriptors.append(descriptor)
        change(descriptor, mode)

    def fail(first: object, second: object) -> None:
        if operation == "fchmod":
            assert isinstance(first, int)
            descriptors.append(first)
        raise PermissionError("simulated filesystem failure")

    with monkeypatch.context() as patch:
        patch.setattr(mf_format.os, "fchmod", record)
        patch.setattr(mf_format.os, operation, fail)
        with pytest.raises(PermissionError, match="^simulated filesystem failure$"):
            mf.write_mf(NEW, path)
    # The failed write must have closed its temporary file and left the old file untouched.
    assert len(descriptors) == 1
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(descriptors[0])
    assert path.read_bytes() == before
    assert permissions(path) == "0o640"
    assert list(tmp_path.iterdir()) == [path]
    # With the patches removed, the same destination accepts a retry and keeps its mode.
    mf.write_mf(NEW, path)
    assert_frame_storage_matches(mf.read_mf(path), NEW)
    assert permissions(path) == "0o640"
    assert list(tmp_path.iterdir()) == [path]


def test_failed_first_write_leaves_nothing_and_can_be_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "frame.mf"

    def fail(temporary: Path, destination: str) -> None:
        raise OSError("simulated filesystem failure")

    with monkeypatch.context() as patch:
        patch.setattr(mf_format.os, "replace", fail)
        with pytest.raises(OSError, match="^simulated filesystem failure$"):
            mf.write_mf(NEW, path)
    # The failed write left no destination and no temporary file, so the retry starts clean.
    assert list(tmp_path.iterdir()) == []
    mf.write_mf(NEW, path)
    assert_frame_storage_matches(mf.read_mf(path), NEW)
    assert list(tmp_path.iterdir()) == [path]


WRITER_BUFFERS = (
    "header",
    "integer-validity",
    "integer-values",
    "string-validity",
    "string-offsets",
    "string-utf8",
    "footer",
)

type WriteFault = Literal["immediate", "partial-enospc", "short"]


class WriterProbe:
    def __init__(
        self,
        patch: pytest.MonkeyPatch,
        destination: Path,
        stage: str | None,
        fault: WriteFault = "immediate",
        *,
        cleanup_fails: bool = False,
        close_error: OSError | None = None,
    ) -> None:
        self.events: list[str] = []
        self.stream: BinaryIO | None = None
        self.descriptor: int | None = None
        self.temporary: Path | None = None
        self.cleanup_error: OSError | None = None
        errno = ENOSPC if fault == "partial-enospc" or stage == "flush" else EIO
        self.error = OSError(errno, f"simulated {stage} failure")
        lstat, replace, unlink = os.lstat, os.replace, Path.unlink

        def reaches(operation: str) -> bool:
            self.events.append(operation)
            return stage == operation

        def lookup(filename: str, *, dir_fd: int | None = None) -> os.stat_result:
            if filename == str(destination) and reaches("metadata"):
                raise self.error
            return lstat(filename, dir_fd=dir_fd)

        class ProbedWriter(BufferedWriter):
            def __init__(stream, raw: FileIO) -> None:
                super().__init__(raw)
                stream.write_calls = 0
                stream.closing = False

            def write(stream, buffer: Buffer, /) -> int:
                operation = WRITER_BUFFERS[stream.write_calls]
                stream.write_calls += 1
                if not reaches(operation):
                    return super().write(buffer)
                if fault == "immediate":
                    raise self.error
                data = memoryview(buffer)
                part = len(data) // 2
                assert 0 < part < len(data)
                super().flush()
                before = os.fstat(stream.fileno()).st_size
                written = super().write(data[:part])
                super().flush()
                assert os.fstat(stream.fileno()).st_size - before == written == part
                if fault == "short":
                    return written
                raise self.error

            def flush(stream) -> None:
                if not stream.closing and reaches("flush"):
                    raise self.error
                super().flush()

            def close(stream) -> None:
                if not stream.closed:
                    stream.closing = True
                    super().close()
                    if reaches("close"):
                        raise self.error
                    if close_error is not None:
                        raise close_error

        def create(filename: Path, mode: str, *, opener: Callable[[str, int], int]) -> BinaryIO:
            assert filename.parent == destination.parent and mode == "xb"
            if reaches("create"):
                raise self.error
            stream = ProbedWriter(FileIO(filename, mode, opener=opener))
            self.stream = stream
            self.descriptor = stream.fileno()
            self.temporary = filename
            return stream

        def commit(source: Path, target: str) -> None:
            assert source == self.temporary and target == str(destination)
            assert self.stream is not None and self.stream.closed
            if reaches("replace"):
                raise self.error
            replace(source, target)

        def cleanup(filename: Path, missing_ok: bool = False) -> None:
            if filename == self.temporary:
                reaches("cleanup")
                if cleanup_fails:
                    self.cleanup_error = PermissionError(
                        EACCES, "simulated unlink failure", filename
                    )
                    raise self.cleanup_error
            unlink(filename, missing_ok=missing_ok)

        if os.name == "posix":
            change_mode = os.fchmod

            def chmod(descriptor: int, mode: int) -> None:
                assert descriptor == self.descriptor
                if reaches("permissions"):
                    raise self.error
                change_mode(descriptor, mode)

            patch.setattr(mf_format.os, "lstat", lookup)
            patch.setattr(mf_format.os, "fchmod", chmod)
        patch.setattr(_atomic, "open", create, raising=False)
        patch.setattr(mf_format.os, "replace", commit)
        patch.setattr(Path, "unlink", cleanup)

    def assert_closed(self) -> None:
        if self.stream is not None:
            assert self.stream.closed
            assert self.descriptor is not None
            with pytest.raises(OSError) as failure:
                os.fstat(self.descriptor)
            assert failure.value.errno == EBADF


@pytest.fixture
def writer_case(tmp_path: Path) -> tuple[mf.DataFrame, Path, bytes]:
    frame = NEW.vstack(NEW).vstack(NEW)
    clean = tmp_path / "clean.mf"
    mf.write_mf(frame, clean)
    canonical = clean.read_bytes()
    clean.unlink()
    return frame, tmp_path / "destination.mf", canonical


def initial_destination(path: Path, existing: bool) -> tuple[bytes | None, str | None]:
    if not existing:
        return None, None
    mf.write_mf(OLD, path)
    if os.name == "posix":
        path.chmod(0o640)
    return path.read_bytes(), permissions(path)


def assert_destination(path: Path, data: bytes | None, mode: str | None) -> None:
    if data is None:
        assert not path.exists()
    else:
        assert path.read_bytes() == data
        assert permissions(path) == mode


@pytest.mark.parametrize(
    ("stage", "fault", "existing"),
    [
        pytest.param(
            stage, fault, existing, id=f"{stage}-{fault}-{'existing' if existing else 'new'}"
        )
        for stage in (*WRITER_BUFFERS, "create", "flush", "close", "replace")
        for fault in (
            ("immediate", "partial-enospc", "short") if stage in WRITER_BUFFERS else ("immediate",)
        )
        for existing in (False, True)
    ]
    + [
        pytest.param(
            "metadata",
            "immediate",
            existing,
            marks=POSIX,
            id=f"metadata-{'existing' if existing else 'new'}",
        )
        for existing in (False, True)
    ]
    + [pytest.param("permissions", "immediate", True, marks=POSIX, id="permissions-existing")],
)
def test_pp5_writer_io_failure_keeps_destination_and_retry_succeeds(
    writer_case: tuple[mf.DataFrame, Path, bytes],
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
    fault: WriteFault,
    existing: bool,
) -> None:
    frame, path, canonical = writer_case
    before, mode = initial_destination(path, existing)
    with monkeypatch.context() as patch:
        probe = WriterProbe(patch, path, stage, fault)
        with pytest.raises(OSError) as failure:
            mf.write_mf(frame, path)
    if fault == "short":
        assert failure.value.errno == EIO
        assert failure.value.strerror == "Short write to MF1 temporary file"
        assert failure.value.filename == str(probe.temporary)
    else:
        assert failure.value is probe.error
    assert probe.events.count(stage) == 1
    if probe.temporary is not None:
        assert probe.events[-1] == "cleanup"
    probe.assert_closed()
    assert_destination(path, before, mode)
    assert list(path.parent.iterdir()) == ([path] if existing else [])
    # The failure left only the original destination, so a retry must replace it normally.
    mf.write_mf(frame, path)
    assert path.read_bytes() == canonical
    if mode is not None:
        assert permissions(path) == mode
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize("existing", [False, True], ids=["new", "existing"])
def test_pp5_unlink_failure_preserves_primary_error_and_retry_succeeds(
    writer_case: tuple[mf.DataFrame, Path, bytes], monkeypatch: pytest.MonkeyPatch, existing: bool
) -> None:
    frame, path, canonical = writer_case
    before, mode = initial_destination(path, existing)
    with monkeypatch.context() as patch:
        probe = WriterProbe(patch, path, "footer", "partial-enospc", cleanup_fails=True)
        with pytest.raises(OSError) as failure:
            mf.write_mf(frame, path)
    assert failure.value is probe.error
    assert probe.cleanup_error is not None
    assert getattr(failure.value, "__notes__", ()) == [
        f"MF1 temporary file cleanup failed: {probe.cleanup_error}"
    ]
    probe.assert_closed()
    assert_destination(path, before, mode)
    temporary = probe.temporary
    assert temporary is not None
    partial = temporary.read_bytes()
    assert partial == canonical[:-2]
    assert set(path.parent.iterdir()) == ({temporary, path} if existing else {temporary})
    # The orphaned partial temporary file remains, and a retry must neither use nor remove it.
    mf.write_mf(frame, path)
    assert path.read_bytes() == canonical
    if mode is not None:
        assert permissions(path) == mode
    assert temporary.read_bytes() == partial
    assert set(path.parent.iterdir()) == {path, temporary}


def test_pp5_close_failure_preserves_write_error_and_retry_succeeds(
    writer_case: tuple[mf.DataFrame, Path, bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    frame, path, canonical = writer_case
    close_error = OSError(EIO, "simulated secondary close failure")
    with monkeypatch.context() as patch:
        probe = WriterProbe(patch, path, "header", "partial-enospc", close_error=close_error)
        with pytest.raises(OSError) as failure:
            mf.write_mf(frame, path)
    assert failure.value is probe.error
    assert getattr(failure.value, "__notes__", ()) == [
        f"MF1 temporary file close failed: {close_error}"
    ]
    probe.assert_closed()
    assert list(path.parent.iterdir()) == []
    # Cleanup still removed the temporary file, so a retry writes the canonical bytes.
    mf.write_mf(frame, path)
    assert path.read_bytes() == canonical


@pytest.mark.parametrize("existing", [False, True], ids=["new", "existing"])
def test_successful_replacement_skips_cleanup(
    writer_case: tuple[mf.DataFrame, Path, bytes], monkeypatch: pytest.MonkeyPatch, existing: bool
) -> None:
    frame, path, canonical = writer_case
    initial_destination(path, existing)
    with monkeypatch.context() as patch:
        probe = WriterProbe(patch, path, None, cleanup_fails=True)
        mf.write_mf(frame, path)
    expected = ["metadata"] if os.name == "posix" else []
    expected.extend(("create", *WRITER_BUFFERS, "flush"))
    if existing and os.name == "posix":
        expected.append("permissions")
    expected.extend(("close", "replace"))
    assert probe.events == expected
    probe.assert_closed()
    assert path.read_bytes() == canonical
    assert list(path.parent.iterdir()) == [path]


def test_missing_destination_directory_names_requested_path(tmp_path: Path) -> None:
    destination = tmp_path / "missing" / "frame.mf"
    with pytest.raises(FileNotFoundError) as failure:
        mf.write_mf(NEW, destination)
    error = failure.value
    assert (error.errno, error.strerror, error.filename) == (
        ENOENT,
        os.strerror(ENOENT),
        str(destination),
    )
    cause = error.__cause__
    assert isinstance(cause, FileNotFoundError)
    assert cause.errno == error.errno
    assert list(tmp_path.iterdir()) == []


def occupy_with_file(path: Path, victim: Path) -> None:
    path.write_bytes(b"occupied")


def occupy_with_dangling_link(path: Path, victim: Path) -> None:
    path.symlink_to(victim)


@pytest.mark.parametrize(
    "occupy",
    [
        pytest.param(occupy_with_file, id="file"),
        pytest.param(occupy_with_dangling_link, id="dangling-link", marks=POSIX),
    ],
)
def test_temporary_name_collisions_are_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, occupy: Callable[[Path, Path], None]
) -> None:
    path, taken, victim = tmp_path / "frame.mf", tmp_path / ".taken.tmp", tmp_path / "victim"
    occupy(taken, victim)
    names = iter(["taken", "taken", "free"])
    monkeypatch.setattr(_atomic, "token_hex", lambda size: next(names))
    mf.write_mf(NEW, path)
    assert_frame_storage_matches(mf.read_mf(path), NEW)
    assert sorted(tmp_path.iterdir()) == sorted([path, taken])
    assert taken.is_symlink() or taken.read_bytes() == b"occupied"
    assert not victim.exists()


def test_exhausted_temporary_names_preserve_every_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, taken = tmp_path / "frame.mf", tmp_path / ".taken.tmp"
    path.write_bytes(GOLDEN)
    taken.write_bytes(b"occupied")
    monkeypatch.setattr(_atomic, "token_hex", lambda size: "taken")
    with pytest.raises(FileExistsError) as error:
        mf.write_mf(NEW, path)
    assert (error.value.errno, error.value.strerror, error.value.filename) == (
        EEXIST,
        "no usable temporary file name",
        str(tmp_path),
    )
    assert path.read_bytes() == GOLDEN
    assert taken.read_bytes() == b"occupied"
    assert sorted(tmp_path.iterdir()) == sorted([path, taken])


def test_platform_without_posix_permissions_skips_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "frame.mf"
    mf.write_mf(OLD, path)

    def unsupported(descriptor: int, mode: int) -> None:
        raise AssertionError("permissions must not change")

    monkeypatch.setattr(_atomic, "_POSIX", False)
    monkeypatch.setattr(mf_format.os, "fchmod", unsupported, raising=False)
    mf.write_mf(NEW, path)
    assert_frame_storage_matches(mf.read_mf(path), NEW)
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("operation", ["read", "write"])
def test_unexpected_validation_assertion_propagates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    path = tmp_path / "valid.mf"
    path.write_bytes(GOLDEN)
    frame = mf.read_mf(path)
    defect = AssertionError("unexpected validation defect")

    def fail_validation(self: Column) -> None:
        raise defect

    monkeypatch.setattr(Column, "check_invariants", fail_validation)
    with pytest.raises(AssertionError) as error:
        if operation == "read":
            mf.read_mf(path)
        else:
            mf.write_mf(frame, path)
    assert error.value is defect
    assert path.read_bytes() == GOLDEN


@pytest.mark.parametrize("debug", [True, False], ids=["debug", "production"])
def test_reader_translates_physical_invariant_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, debug: bool
) -> None:
    monkeypatch.setattr("miniframe.column.DEBUG_INVARIANTS", debug)
    path = tmp_path / "invalid.mf"
    path.write_bytes(wire(2, [(b"x", 1, 1, [bytes([1]), pack("<2q", 5, -1)])]))
    with pytest.raises(mf.CorruptedFileError) as failure:
        mf.read_mf(path)
    assert str(failure.value) == "Column 'x': nonzero value at a null position"
    assert isinstance(failure.value.__cause__, mf.InvariantViolation)


@pytest.fixture
def checked_columns(monkeypatch: pytest.MonkeyPatch) -> list[Column]:
    """Record every Column whose invariants are checked, after running the real check."""
    checked: list[Column] = []
    validate = Column.check_invariants

    def record(column: Column) -> None:
        validate(column)
        checked.append(column)

    monkeypatch.setattr(Column, "check_invariants", record)
    return checked


def computed_frames() -> tuple[mf.DataFrame, mf.DataFrame]:
    """Return a source frame and its projection through scalar, row-local and window paths."""
    frame = mf.DataFrame({"k": ["a", "a", "b"], "x": [1, None, 3]})
    result = frame.select(
        mf.lit(4).alias("scalar"),
        (mf.col("x") + 1).alias("plus"),
        (mf.col("x") > 1).alias("above"),
        mf.col("x").sum().over("k").alias("group"),
    )
    return frame, result


def test_construction_checks_cover_computed_columns(checked_columns: list[Column]) -> None:
    frame, result = computed_frames()
    assert list(result.rows()) == [(4, 2, False, 1), (4, None, None, 1), (4, 4, True, 3)]
    for column in (*frame._columns.values(), *result._columns.values()):
        assert checked_columns.count(column) == 1


def test_construction_checks_cover_decoded_columns(
    tmp_path: Path, checked_columns: list[Column]
) -> None:
    _, result = computed_frames()
    path = tmp_path / "verified.mf"
    mf.write_mf(result, path)
    checked_columns.clear()
    restored = mf.read_mf(path)
    assert restored.equals(result)
    assert checked_columns == list(restored._columns.values())
