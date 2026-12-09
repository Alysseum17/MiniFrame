"""Filesystem contracts shared by the CSV and MF1 readers and writers."""

import os
from collections.abc import Callable, Iterator
from errno import EACCES, EIO, ENOENT, ENOSPC, EPERM, EXDEV
from pathlib import Path
from stat import S_IMODE
from typing import Any, BinaryIO, cast

import pytest
from strategies import frame_snapshot

import miniframe as mf
from miniframe.io import _atomic

POSIX = pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
FRAME = mf.DataFrame(
    {"i": [1, None, -3], "s": ["a", "", None]}, schema={"i": mf.Int64, "s": mf.String}
)
OLD = b"previous destination bytes"

type Writer = Callable[[mf.DataFrame, str | os.PathLike[str]], None]
type Reader = Callable[[str | os.PathLike[str]], mf.DataFrame]


def read_csv_back(path: str | os.PathLike[str]) -> mf.DataFrame:
    return mf.read_csv(path, schema=FRAME.schema, null_values=("",))


WRITERS = [
    pytest.param(mf.write_csv, read_csv_back, id="csv"),
    pytest.param(mf.write_mf, mf.read_mf, id="mf1"),
]
READERS = [pytest.param(mf.read_csv, id="csv"), pytest.param(mf.read_mf, id="mf1")]


class TextPath:
    """A path object whose text form is chosen by the test."""

    def __init__(self, text: str) -> None:
        self.text = text

    def __fspath__(self) -> str:
        return self.text


def mode_of(path: Path) -> int:
    return S_IMODE(os.lstat(path).st_mode)


def assert_restored(read: Reader, path: Path) -> None:
    restored = read(path)
    assert restored.schema == FRAME.schema
    assert restored.rows() == [(1, "a"), (None, ""), (-3, None)]


@pytest.fixture
def read_only(tmp_path: Path) -> Iterator[Path]:
    path = tmp_path / "destination"
    path.write_bytes(OLD)
    path.chmod(0o444)
    yield path
    path.chmod(0o644)


@POSIX
@pytest.mark.parametrize(("write", "read"), WRITERS)
def test_read_only_destination_is_replaced_not_written_in_place(
    read_only: Path, write: Writer, read: Reader
) -> None:
    link = read_only.with_name("link")
    os.link(read_only, link)
    before = frame_snapshot(FRAME)
    write(FRAME, read_only)
    assert mode_of(read_only) == 0o444
    assert_restored(read, read_only)
    assert link.read_bytes() == OLD
    assert not os.path.samefile(link, read_only)
    assert sorted(read_only.parent.iterdir()) == sorted([read_only, link])
    assert frame_snapshot(FRAME) == before


class FailingStream:
    """Forward to the temporary file, failing one stage of the write."""

    def __init__(self, stream: BinaryIO, stage: str) -> None:
        self.stream = stream
        self.stage = stage

    def write(self, buffer: bytes) -> int:
        if self.stage == "write":
            raise OSError(EIO, "simulated write failure")
        return self.stream.write(buffer)

    def flush(self) -> None:
        if self.stage == "flush":
            raise OSError(ENOSPC, "simulated flush failure")
        self.stream.flush()

    def fileno(self) -> int:
        return self.stream.fileno()

    def close(self) -> None:
        self.stream.close()

    @property
    def closed(self) -> bool:
        return self.stream.closed


@POSIX
@pytest.mark.parametrize(("write", "read"), WRITERS)
@pytest.mark.parametrize("stage", ["write", "flush", "permissions", "replace"])
def test_failed_write_keeps_read_only_destination(
    read_only: Path, monkeypatch: pytest.MonkeyPatch, write: Writer, read: Reader, stage: str
) -> None:
    create = _atomic._create_temporary
    injected = OSError(EIO, f"simulated {stage} failure")

    def failing_create(directory: Path, mode: int) -> tuple[Path, FailingStream]:
        temporary, stream = create(directory, mode)
        return temporary, FailingStream(stream, stage)

    def fail(*args: object) -> None:
        raise injected

    before = frame_snapshot(FRAME)
    with monkeypatch.context() as patch:
        patch.setattr(_atomic, "_create_temporary", failing_create)
        if stage == "permissions":
            patch.setattr(_atomic.os, "fchmod", fail)
        if stage == "replace":
            patch.setattr(_atomic.os, "replace", fail)
        with pytest.raises(OSError) as failure:
            write(FRAME, read_only)
    if stage in ("permissions", "replace"):
        assert failure.value is injected
    else:
        assert failure.value.strerror == f"simulated {stage} failure"
    assert read_only.read_bytes() == OLD
    assert mode_of(read_only) == 0o444
    assert list(read_only.parent.iterdir()) == [read_only]
    assert frame_snapshot(FRAME) == before


def destination(tmp_path: Path, existing: bool) -> tuple[Path, bytes | None, int | None]:
    path = tmp_path / "destination"
    if not existing:
        return path, None, None
    path.write_bytes(OLD)
    path.chmod(0o640)
    return path, OLD, mode_of(path)


def assert_destination(path: Path, data: bytes | None, mode: int | None) -> None:
    assert list(path.parent.iterdir()) == ([] if data is None else [path])
    if data is not None:
        assert path.read_bytes() == data
        assert mode is None or os.name != "posix" or mode_of(path) == mode


def denied(phase: str, code: int) -> tuple[Callable[..., object], list[OSError]]:
    """Return the patched name and a replacement that records the OS error it raises."""
    raised: list[OSError] = []

    def refuse_create(name: object, *args: object, **kwargs: object) -> object:
        error = PermissionError(code, os.strerror(code), str(name))
        raised.append(error)
        raise error

    def refuse_replace(source: object, target: object) -> None:
        error = PermissionError(code, os.strerror(code), str(source), None, str(target))
        raised.append(error)
        raise error

    return (refuse_create if phase == "create" else refuse_replace), raised


@pytest.mark.parametrize(("write", "read"), WRITERS)
@pytest.mark.parametrize("phase", ["create", "replace"])
@pytest.mark.parametrize("existing", [False, True], ids=["new", "existing"])
@pytest.mark.parametrize("code", [EACCES, EPERM], ids=["EACCES", "EPERM"])
def test_destination_permission_error_names_the_requested_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    write: Writer,
    read: Reader,
    phase: str,
    existing: bool,
    code: int,
) -> None:
    path, data, mode = destination(tmp_path, existing)
    refuse, raised = denied(phase, code)
    before = frame_snapshot(FRAME)
    with monkeypatch.context() as patch:
        if phase == "create":
            patch.setattr(_atomic, "open", refuse, raising=False)
        else:
            patch.setattr(_atomic.os, "replace", refuse)
        with pytest.raises(PermissionError) as failure:
            write(FRAME, TextPath(str(path)))
    error = failure.value
    assert type(error) is PermissionError
    assert (error.errno, error.strerror, error.filename, error.filename2) == (
        code,
        os.strerror(code),
        str(path),
        None,
    )
    assert len(raised) == 1 and error.__cause__ is raised[0]
    assert raised[0].filename != str(path)
    assert_destination(path, data, mode)
    assert frame_snapshot(FRAME) == before


@pytest.mark.parametrize(("write", "read"), WRITERS)
@pytest.mark.parametrize(
    ("operation", "make_error"),
    [
        pytest.param("open", lambda: OSError(EIO, "simulated create failure"), id="create-eio"),
        pytest.param(
            "replace", lambda: OSError(EXDEV, "simulated replace failure"), id="replace-exdev"
        ),
        pytest.param("replace", lambda: PermissionError("no errno"), id="replace-without-errno"),
        pytest.param(
            "fchmod", lambda: PermissionError(EPERM, "simulated mode failure"), id="fchmod"
        ),
    ],
)
def test_other_filesystem_failures_are_not_renamed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    write: Writer,
    read: Reader,
    operation: str,
    make_error: Callable[[], OSError],
) -> None:
    if operation == "fchmod" and os.name != "posix":
        pytest.skip("POSIX permission bits")
    path, data, mode = destination(tmp_path, True)
    error = make_error()

    def fail(*args: object, **kwargs: object) -> None:
        raise error

    with monkeypatch.context() as patch:
        if operation == "open":
            patch.setattr(_atomic, "open", fail, raising=False)
        else:
            patch.setattr(_atomic.os, operation, fail)
        with pytest.raises(OSError) as failure:
            write(FRAME, path)
    assert failure.value is error
    assert failure.value.__cause__ is None
    assert_destination(path, data, mode)


def test_permission_error_from_chunk_production_is_not_renamed(tmp_path: Path) -> None:
    path = tmp_path / "destination"
    error = PermissionError(EACCES, "raised while producing data", "input")

    def chunks() -> Iterator[bytes]:
        yield b"partial"
        raise error

    with pytest.raises(PermissionError) as failure:
        _atomic.atomic_write(str(path), chunks(), "CSV")
    assert failure.value is error
    assert failure.value.filename == "input"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(("write", "read"), WRITERS)
@pytest.mark.parametrize("phase", ["create", "replace"])
def test_cleanup_completes_before_a_renamed_permission_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, write: Writer, read: Reader, phase: str
) -> None:
    path, data, mode = destination(tmp_path, True)
    refuse, raised = denied(phase, EACCES)
    unlink = Path.unlink
    removed: list[Path] = []

    def record(item: Path, missing_ok: bool = False) -> None:
        removed.append(item)
        unlink(item, missing_ok=missing_ok)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", record)
        if phase == "create":
            patch.setattr(_atomic, "open", refuse, raising=False)
        else:
            patch.setattr(_atomic.os, "replace", refuse)
        with pytest.raises(PermissionError) as failure:
            write(FRAME, path)
    assert failure.value.filename == str(path)
    assert removed == ([] if phase == "create" else [Path(raised[0].filename)])
    assert getattr(failure.value, "__notes__", []) == []
    assert_destination(path, data, mode)


@pytest.mark.parametrize(("write", "read"), WRITERS)
def test_failed_cleanup_note_stays_on_the_renamed_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, write: Writer, read: Reader
) -> None:
    path, data, mode = destination(tmp_path, True)
    refuse, raised = denied("replace", EACCES)
    cleanup_error = OSError(EIO, "simulated unlink failure")

    def broken_unlink(item: Path, missing_ok: bool = False) -> None:
        raise cleanup_error

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", broken_unlink)
        patch.setattr(_atomic.os, "replace", refuse)
        with pytest.raises(PermissionError) as failure:
            write(FRAME, path)
    label = "CSV" if write is mf.write_csv else "MF1"
    assert failure.value.filename == str(path)
    assert failure.value.__cause__ is raised[0]
    assert failure.value.__notes__ == [f"{label} temporary file cleanup failed: {cleanup_error}"]
    leftover = Path(raised[0].filename)
    assert sorted(tmp_path.iterdir()) == sorted([path, leftover])
    assert path.read_bytes() == OLD
    leftover.unlink()


def permissions_are_enforced(directory: Path) -> bool:
    probe = directory / "probe"
    try:
        probe.write_bytes(b"")
    except PermissionError:
        return True
    probe.unlink()
    return False


@POSIX
@pytest.mark.parametrize(("write", "read"), WRITERS)
@pytest.mark.parametrize("existing", [False, True], ids=["new", "existing"])
def test_unwritable_directory_reports_the_destination(
    tmp_path: Path, write: Writer, read: Reader, existing: bool
) -> None:
    directory = tmp_path / "locked"
    directory.mkdir()
    path, data, mode = destination(directory, existing)
    directory.chmod(0o555)
    try:
        if not permissions_are_enforced(directory):
            pytest.skip("this process bypasses directory permissions")
        with pytest.raises(PermissionError) as failure:
            write(FRAME, path)
    finally:
        directory.chmod(0o755)
    error = failure.value
    assert (error.errno, error.filename, error.filename2) == (EACCES, str(path), None)
    cause = error.__cause__
    assert isinstance(cause, PermissionError) and cause.errno == EACCES
    assert Path(cause.filename).parent == directory and cause.filename != str(path)
    assert_destination(path, data, mode)


@pytest.mark.parametrize(("write", "read"), WRITERS)
@pytest.mark.parametrize("path", ["", TextPath("")], ids=["str", "pathlike"])
def test_empty_output_path_is_rejected_before_touching_the_filesystem(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    write: Writer,
    read: Reader,
    path: str | TextPath,
) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        raise AssertionError("the filesystem must not be touched")

    monkeypatch.chdir(tmp_path)
    before = frame_snapshot(FRAME)
    with monkeypatch.context() as patch:
        patch.setattr(_atomic, "_replaced_mode", unexpected)
        patch.setattr(_atomic, "_create_temporary", unexpected)
        patch.setattr(_atomic.os, "replace", unexpected)
        with pytest.raises(FileNotFoundError) as failure:
            write(FRAME, path)
    error = failure.value
    assert type(error) is FileNotFoundError
    assert (error.errno, error.strerror, error.filename, error.filename2) == (
        ENOENT,
        os.strerror(ENOENT),
        "",
        None,
    )
    assert list(tmp_path.iterdir()) == []
    assert frame_snapshot(FRAME) == before


@pytest.mark.parametrize("read", READERS)
@pytest.mark.parametrize("path", ["", TextPath("")], ids=["str", "pathlike"])
def test_empty_input_path_is_a_missing_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, read: Reader, path: str | TextPath
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError) as failure:
        read(path)
    error = failure.value
    assert (error.errno, error.strerror, error.filename) == (ENOENT, os.strerror(ENOENT), "")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(
            lambda: mf.write_csv(FRAME, "", null_value=cast(Any, 5)), id="write-csv-marker"
        ),
        pytest.param(lambda: mf.write_csv(FRAME, "", line_ending="\t"), id="write-csv-ending"),
        pytest.param(lambda: mf.write_mf(cast(Any, None), ""), id="write-mf-frame"),
        pytest.param(lambda: mf.read_csv("", schema=cast(Any, {"i": 5})), id="read-csv-schema"),
        pytest.param(lambda: mf.read_csv("", null_values=cast(Any, 5)), id="read-csv-markers"),
    ],
)
def test_argument_errors_still_precede_an_empty_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, call: Callable[[], object]
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises((TypeError, ValueError, mf.SchemaError)) as failure:
        call()
    assert not isinstance(failure.value, OSError)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(("write", "read"), WRITERS)
def test_dot_and_blank_paths_are_not_treated_as_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, write: Writer, read: Reader
) -> None:
    monkeypatch.chdir(tmp_path)
    write(FRAME, " ")
    assert_restored(read, tmp_path / " ")
    with pytest.raises(OSError) as failure:
        write(FRAME, Path(""))
    assert not isinstance(failure.value, FileNotFoundError)
    assert failure.value.filename2 == "."
    assert list(tmp_path.iterdir()) == [tmp_path / " "]
