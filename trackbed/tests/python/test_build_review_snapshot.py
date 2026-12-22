"""Behavioral tests for the local adversarial-review snapshot builder."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

SCRIPT = Path(__file__).resolve().parents[2] / "skills/pr:adversarial-review/scripts/build-review-snapshot.py"
snapshot = load_script("build_review_snapshot", SCRIPT)
OID = b"a" * 40
REAL_POPEN = subprocess.Popen


class SnapshotTestCase(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.target = self.root / "snapshot"
        self.target.mkdir()


class SnapshotFilesTests(SnapshotTestCase):
    def test_reads_names_and_modes_without_interpreting_them(self) -> None:
        tree = b"100755 blob %b\tdir/tab\there\nnewline\x00100644 blob %b\t\xff.txt\x00" % (OID, b"b" * 64)

        self.assertEqual(
            snapshot.snapshot_files(tree, self.target),
            [
                (self.target / "dir" / "tab\there\nnewline", 0o755, OID),
                (self.target / os.fsdecode(b"\xff.txt"), 0o644, b"b" * 64),
            ],
        )
        self.assertEqual(snapshot.snapshot_files(b"", self.target), [])

    def test_rejects_entries_a_snapshot_cannot_hold(self) -> None:
        valid = b"100644 blob %b\tfile\x00" % OID
        for entry, message in (
            (b"100644 blob %b\tcut-short" % OID, "tracked tree entry was malformed"),
            (b"100644 blob %b no-tab\x00" % OID, "tracked tree entry was malformed"),
            (b"100644 %b\tno-kind\x00" % OID, "tracked tree entry was malformed"),
            (b"100644 blob %b\t../outside\x00" % OID, "tracked tree contains an unsafe path"),
            (b"100644 blob %b\t/absolute\x00" % OID, "tracked tree contains an unsafe path"),
            (b"100644 blob %b\tdir/./file\x00" % OID, "tracked tree contains an unsafe path"),
            (
                b"160000 commit %b\tmodule\x00" % OID,
                "tracked tree entry is unsupported for isolated review: module (commit)",
            ),
            (
                b"120000 blob %b\tlink\x00" % OID,
                "tracked tree entry mode is unsupported for isolated review: link (120000)",
            ),
            (b"100644 blob --batch\tfile\x00", "tracked tree object ID was malformed"),
            (b"100644 blob %b\tfile\x00" % OID.upper(), "tracked tree object ID was malformed"),
        ):
            with self.subTest(entry=entry):
                with self.assertRaises(ValueError) as raised:
                    snapshot.snapshot_files(valid + entry, self.target)
                self.assertEqual(str(raised.exception), message)


class WriteSnapshotTests(SnapshotTestCase):
    def git(self, *args: str, data: bytes | None = None) -> bytes:
        return subprocess.run(["git", *args], cwd=self.root, input=data, check=True, capture_output=True).stdout

    def build(self, tree: bytes, batch_command: list[str] | None = None) -> str | int | None:
        """Run the script's entry point in the repository and return its exit message."""
        tree_file = self.root / "tree"
        tree_file.write_bytes(tree)

        def popen(command: list[str], **options: Any) -> subprocess.Popen[bytes]:
            return REAL_POPEN(batch_command or command, cwd=self.root, **options)

        with mock.patch.object(snapshot.subprocess, "Popen", side_effect=popen):
            try:
                snapshot.main([str(tree_file), str(self.target)])
            except SystemExit as stop:
                return stop.code
        return None

    def test_copies_exact_bytes_and_modes(self) -> None:
        self.git("init", "--quiet")
        # Larger than one read and one pipe buffer, so a partial copy would show.
        contents = {
            "nested/run.sh": b"\x00\xff\nno final newline",
            "big.bin": os.urandom(3 * 1024 * 1024),
            "empty": b"",
        }
        tree = b""
        for name, content in contents.items():
            oid = self.git("hash-object", "-w", "--stdin", data=content).strip()
            tree += b"%b blob %b\t%b\x00" % (b"100755" if name.endswith(".sh") else b"100644", oid, name.encode())

        self.assertIsNone(self.build(tree))

        written = {str(path.relative_to(self.target)): path for path in self.target.rglob("*") if path.is_file()}
        self.assertEqual({name: path.read_bytes() for name, path in written.items()}, contents)
        self.assertEqual(
            {name: path.stat().st_mode & 0o777 for name, path in written.items()},
            {"nested/run.sh": 0o755, "big.bin": 0o644, "empty": 0o644},
        )

    def test_writes_nothing_when_a_later_entry_is_unsupported(self) -> None:
        self.git("init", "--quiet")
        oid = self.git("hash-object", "-w", "--stdin", data=b"kept out").strip()

        message = self.build(b"100644 blob %b\tfile\x00120000 blob %b\tlink\x00" % (oid, oid))

        self.assertEqual(message, "tracked tree entry mode is unsupported for isolated review: link (120000)")
        self.assertEqual(list(self.target.iterdir()), [])

    def test_stops_when_an_object_is_missing(self) -> None:
        self.git("init", "--quiet")

        message = self.build(b"100644 blob %b\tfile\x00" % OID)

        self.assertEqual(message, f"invalid blob header for {self.target / 'file'}")

    def test_stops_on_broken_git_output(self) -> None:
        header = OID + b" blob 4\n"
        for response, status, message in (
            (OID + b" tree 4\nbody\n", 0, "invalid blob header for {file}"),
            (OID + b" blob -4\nbody\n", 0, "invalid blob header for {file}"),
            (b"", 0, "invalid blob header for {file}"),
            (header + b"bo", 0, "truncated blob for {file}"),
            (header + b"body!", 0, "missing blob delimiter for {file}"),
            (header + b"body\n", 42, "git cat-file --batch failed"),
        ):
            with self.subTest(response=response, status=status):
                fake_git = (
                    "import sys; sys.stdin.buffer.readline();"
                    f"sys.stdout.buffer.write({response!r}); sys.stdout.flush(); sys.exit({status})"
                )
                stop = self.build(b"100644 blob %b\tfile\x00" % OID, [sys.executable, "-c", fake_git])
                self.assertEqual(stop, message.format(file=self.target / "file"))

    def test_reports_an_unreadable_tree_file(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            snapshot.main([str(self.root / "missing"), str(self.target)])

        self.assertIn("missing", str(stop.exception.code))


if __name__ == "__main__":
    unittest.main()
