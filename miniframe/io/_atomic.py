"""Atomic replacement of a file through a temporary file in its directory."""

import os
from collections.abc import Iterable
from errno import EEXIST, EIO, ENOENT
from pathlib import Path
from secrets import token_hex
from stat import S_ISREG
from typing import BinaryIO

_POSIX = os.name == "posix"
_TEMPORARY_ATTEMPTS = 100

type Buffer = bytes | bytearray | memoryview


def _replaced_mode(path: str) -> int | None:
    """Return the permission bits to keep, or None if path is not an existing regular file."""
    if not _POSIX:
        return None
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return None
    return mode & 0o777 if S_ISREG(mode) else None


def _create_temporary(directory: Path, mode: int) -> tuple[Path, BinaryIO]:
    """Exclusively create a randomly named file whose mode is restricted by the umask."""
    for _ in range(_TEMPORARY_ATTEMPTS):
        temporary = directory / f".{token_hex(16)}.tmp"
        try:
            stream = open(temporary, "xb", opener=lambda name, flags: os.open(name, flags, mode))
        except FileExistsError:
            continue
        return temporary, stream
    raise FileExistsError(EEXIST, "no usable temporary file name", str(directory))


def atomic_write(filename: str, chunks: Iterable[Buffer], label: str) -> None:
    """Write byte chunks to a temporary file, then replace filename with it.

    Chunks are consumed lazily, so errors raised while producing them leave filename unchanged.
    """
    directory = Path(filename).parent.absolute()
    mode = _replaced_mode(filename)
    try:
        temporary, stream = _create_temporary(directory, 0o666 if mode is None else 0o600)
    except FileNotFoundError as error:
        if error.errno != ENOENT:
            raise
        raise FileNotFoundError(error.errno, error.strerror, filename) from error

    try:
        for buffer in chunks:
            if stream.write(buffer) != len(buffer):
                raise OSError(EIO, f"Short write to {label} temporary file", str(temporary))
        stream.flush()
        if mode is not None:
            os.fchmod(stream.fileno(), mode)
        stream.close()
        os.replace(temporary, filename)
    except BaseException as error:
        if not stream.closed:
            try:
                stream.close()
            except OSError as close_error:
                error.add_note(f"{label} temporary file close failed: {close_error}")
        try:
            temporary.unlink(missing_ok=True)
        except OSError as cleanup_error:
            error.add_note(f"{label} temporary file cleanup failed: {cleanup_error}")
        raise
