"""Minimum-runtime smoke tests for the session-search extractors."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = PLUGIN_ROOT / "skills" / "session:automate-repeats" / "scripts"


class SessionSearchPython38Tests(unittest.TestCase):
    def test_extractors_start_with_empty_input(self):
        for name in (
            "extract-errors.py",
            "extract-metadata.py",
            "extract-skill-usage.py",
            "extract-skeleton.py",
        ):
            with self.subTest(name=name):
                result = subprocess.run(
                    [sys.executable, "-B", str(SCRIPTS / name)],
                    input="",
                    text=True,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_metadata_treats_arguments_after_delimiter_as_files(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            filenames = ["--cwd-filter=unmatched.jsonl", "session.jsonl"]
            for filename in filenames:
                (Path(tmp_dir) / filename).write_text("", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS / "extract-metadata.py"), "--", *filenames],
                cwd=tmp_dir,
                input="",
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["files_processed"], 2)

    def test_shared_transcript_interfaces(self):
        result = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("test_transcripts.py"))],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
