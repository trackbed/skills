"""Atomic replacement of UTF-8 text files."""

from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path


class AtomicWriteError(OSError):
    """The destination is not a regular file."""


def atomic_write(path: Path, text: str, *, mode: int | None = None, replace_symlink: bool = False) -> None:
    """Write in the same directory and replace the destination after the write succeeds.

    Without an explicit mode, preserve an existing file's mode or use 0600 for a new file.
    With replace_symlink, replace the link itself and use the new-file mode by default.
    Callers must serialize the entire read-modify-write sequence when updating the same path concurrently.
    """
    try:
        existing = path.lstat()
    except FileNotFoundError:
        existing = None
    if existing is not None and not stat.S_ISREG(existing.st_mode):
        if not (replace_symlink and stat.S_ISLNK(existing.st_mode)):
            raise AtomicWriteError(f"{path}: the output must be a regular file path")
        existing = None
    if mode is None:
        mode = 0o600 if existing is None else stat.S_IMODE(existing.st_mode)
    handle, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
        os.replace(temp_name, path)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise
