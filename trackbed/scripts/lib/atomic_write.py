"""Atomic replacement of files from text, bytes, or a text stream."""

from __future__ import annotations

import os
import stat
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal, TextIO


class AtomicWriteError(OSError):
    """The destination is not a regular file."""


def atomic_write(
    path: Path, text: str | bytes, *, mode: int | Literal["umask"] | None = None, replace_symlink: bool = False
) -> None:
    """Write UTF-8 text or raw bytes and atomically replace the destination.

    Without an explicit mode, preserve an existing file's mode or use 0600 for a new file.
    Use mode="umask" to apply the process umask to the normal file creation mode.
    With replace_symlink, replace the link itself and use the new-file mode by default.
    Callers must serialize the entire read-modify-write sequence when updating the same path concurrently.
    """
    with _atomic_file(path, mode=mode, replace_symlink=replace_symlink) as descriptor:
        with open(descriptor, "wb", closefd=False) as stream:
            stream.write(text.encode("utf-8") if isinstance(text, str) else text)


@contextmanager
def atomic_text_writer(path: str | Path, *, mode: int | None = None, replace_symlink: bool = False) -> Iterator[TextIO]:
    """Stream UTF-8 text and publish the file only after the context exits successfully."""
    with _atomic_file(path, mode=mode, replace_symlink=replace_symlink) as descriptor:
        with open(descriptor, "w", encoding="utf-8", newline="\n", closefd=False) as stream:
            yield stream


@contextmanager
def _atomic_file(path: str | Path, *, mode: int | Literal["umask"] | None, replace_symlink: bool) -> Iterator[int]:
    try:
        existing = os.lstat(path)
    except FileNotFoundError:
        existing = None
    if existing is not None and not stat.S_ISREG(existing.st_mode):
        if not (replace_symlink and stat.S_ISLNK(existing.st_mode)):
            raise AtomicWriteError(f"{path}: the output must be a regular file path")
        existing = None
    if mode is None:
        mode = 0o600 if existing is None else stat.S_IMODE(existing.st_mode)

    # Creating the file beside the destination also inherits the directory's group and ACLs.
    temporary = Path(path).parent / f".trackbed-write-{uuid.uuid4().hex}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    descriptor = os.open(temporary, flags, 0o666 if mode == "umask" else 0o600)
    try:
        try:
            yield descriptor
            if mode != "umask":
                if hasattr(os, "fchmod"):
                    os.fchmod(descriptor, mode)
                else:
                    temporary.chmod(mode)
        finally:
            os.close(descriptor)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
