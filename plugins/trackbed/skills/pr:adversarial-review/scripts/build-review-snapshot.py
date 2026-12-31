#!/usr/bin/env python3
"""Write the files of a Git tree into the snapshot a local reviewer reads.

  build-review-snapshot.py TREE_FILE SNAPSHOT_DIR

TREE_FILE holds the output of `git ls-tree -rz --full-tree`. Run the script in the
repository that owns those blobs. File content comes from the raw blobs, so no
checkout filter runs. The script stops before writing anything when an entry is
not a regular file or its path could leave SNAPSHOT_DIR.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import IO, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
from review_process import object_id_pattern

FILE_MODES = {b"100644": 0o644, b"100755": 0o755}


class SnapshotFile(NamedTuple):
    destination: Path
    mode: int
    oid: bytes


def snapshot_files(tree: bytes, snapshot_dir: Path) -> list[SnapshotFile]:
    """Decode NUL-terminated `git ls-tree` records."""
    oid_pattern = object_id_pattern()
    files = []
    records = tree.split(b"\0")
    if records.pop():
        raise ValueError("tracked tree entry was malformed")
    for record in records:
        metadata, separator, path = record.partition(b"\t")
        fields = metadata.split()
        if not separator or len(fields) != 3:
            raise ValueError("tracked tree entry was malformed")
        mode, kind, oid = fields
        if any(part in (b"", b".", b"..") for part in path.split(b"/")):
            raise ValueError("tracked tree contains an unsafe path")
        name = os.fsdecode(path)
        if kind != b"blob":
            raise ValueError(f"tracked tree entry is unsupported for isolated review: {name} ({os.fsdecode(kind)})")
        if mode not in FILE_MODES:
            raise ValueError(
                f"tracked tree entry mode is unsupported for isolated review: {name} ({os.fsdecode(mode)})"
            )
        if not oid_pattern.fullmatch(oid.decode("ascii", errors="replace")):
            raise ValueError("tracked tree object ID was malformed")
        files.append(SnapshotFile(snapshot_dir / name, FILE_MODES[mode], oid))
    return files


def write_blob(response: IO[bytes], file: SnapshotFile) -> None:
    """Copy one `git cat-file --batch` response to its destination."""
    destination = file.destination
    header = response.readline().split()
    if len(header) != 3 or header[:2] != [file.oid, b"blob"] or not header[2].isdigit():
        raise ValueError(f"invalid blob header for {destination}")
    remaining = int(header[2])
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as output:
        while remaining:
            chunk = response.read(min(remaining, 1024 * 1024))
            if not chunk:
                raise ValueError(f"truncated blob for {destination}")
            output.write(chunk)
            remaining -= len(chunk)
        if response.read(1) != b"\n":
            raise ValueError(f"missing blob delimiter for {destination}")
        os.fchmod(output.fileno(), file.mode)


def write_snapshot(files: Sequence[SnapshotFile]) -> None:
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as batch:
        assert batch.stdin is not None and batch.stdout is not None
        try:
            for file in files:
                # Drain each response before sending the next request so neither pipe fills.
                batch.stdin.write(file.oid + b"\n")
                batch.stdin.flush()
                write_blob(batch.stdout, file)
            batch.stdin.close()
            if batch.wait():
                raise ValueError("git cat-file --batch failed")
        finally:
            if batch.poll() is None:
                batch.kill()


def main(argv: Sequence[str]) -> None:
    tree_file, snapshot_dir = argv
    try:
        write_snapshot(snapshot_files(Path(tree_file).read_bytes(), Path(snapshot_dir)))
    except (OSError, ValueError) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main(sys.argv[1:])
