"""Atomic text writes preserve the destination until replacement."""

import os
import stat
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "lib"))
import atomic_write  # noqa: E402


class AtomicWriteTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "state.json"

    def test_creates_private_file_and_preserves_or_overrides_mode(self):
        atomic_write.atomic_write(self.path, "café\n")
        self.assertEqual(self.path.read_bytes(), "café\n".encode())
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.path.chmod(0o640)
        atomic_write.atomic_write(self.path, "new")
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o640)
        atomic_write.atomic_write(self.path, "private", mode=0o600)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

    def test_rejects_symlink_and_preserves_target(self):
        target = self.path.with_name("target")
        target.write_text("old", encoding="utf-8")
        self.path.symlink_to(target)

        with self.assertRaises(atomic_write.AtomicWriteError):
            atomic_write.atomic_write(self.path, "new")

        self.assertTrue(self.path.is_symlink())
        self.assertEqual(target.read_text(encoding="utf-8"), "old")

    def test_writes_binary_contents_to_long_valid_filename(self):
        name_max = os.pathconf(self.path.parent, "PC_NAME_MAX")
        path = self.path.with_name("i" * name_max)

        atomic_write.atomic_write(path, b"DIRC\x00\xff", mode=0o640)

        self.assertEqual(path.read_bytes(), b"DIRC\x00\xff")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)

    @unittest.skipUnless(sys.platform == "linux", "tests Linux setgid inheritance")
    def test_temporary_file_inherits_the_destination_directory_group(self):
        self.path.parent.chmod(0o2700)
        replace = os.replace

        def check_inheritance(source, destination):
            self.assertEqual(Path(source).parent, self.path.parent)
            self.assertEqual(Path(source).stat().st_gid, self.path.parent.stat().st_gid)
            replace(source, destination)

        with mock.patch.object(atomic_write.os, "replace", side_effect=check_inheritance):
            atomic_write.atomic_write(self.path, "shared")

    def test_write_and_replace_failures_preserve_destination_and_clean_up(self):
        atomic_write.atomic_write(self.path, "old")

        with self.assertRaises(UnicodeEncodeError):
            atomic_write.atomic_write(self.path, chr(0xD800))
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertEqual(self.path.read_text(encoding="utf-8"), "old")

        with mock.patch.object(atomic_write.os, "replace", side_effect=OSError("replace failed")):
            with self.assertRaisesRegex(OSError, "replace failed"):
                atomic_write.atomic_write(self.path, "new")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertEqual(self.path.read_text(encoding="utf-8"), "old")

    def test_concurrent_writers_use_separate_temporary_files(self):
        atomic_write.atomic_write(self.path, "old")
        replace = atomic_write.os.replace
        ready_to_replace = Barrier(2, timeout=5)

        def replace_together(source, destination):
            ready_to_replace.wait()
            replace(source, destination)

        with mock.patch.object(atomic_write.os, "replace", side_effect=replace_together):
            with ThreadPoolExecutor(max_workers=2) as writers:
                list(writers.map(lambda text: atomic_write.atomic_write(self.path, text), ("first", "second")))

        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertIn(self.path.read_text(encoding="utf-8"), ("first", "second"))
