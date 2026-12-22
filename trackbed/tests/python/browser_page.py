"""Open a page in Chrome for tests of what its scripts do."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


def render(test: unittest.TestCase, body: str) -> str:
    """Return the page's DOM after its scripts have run, or skip the test without Chrome."""
    chrome = (
        os.environ.get("TRACKBED_BROWSER_SMOKE_CHROME")
        or shutil.which("google-chrome")
        or shutil.which("chromium")
        or shutil.which("chromium-browser")
        or shutil.which("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    )
    if not chrome:
        test.skipTest("Chrome or Chromium is required for this browser test")
    with tempfile.TemporaryDirectory() as tmp_dir:
        directory = Path(tmp_dir)
        fixture = directory / "fixture.html"
        fixture.write_text("<!doctype html><meta charset=utf-8>" + body, encoding="utf-8")
        browser = subprocess.run(
            [
                chrome,
                "--headless=new",
                "--virtual-time-budget=3000",
                "--disable-background-networking",
                "--disable-dev-shm-usage",
                f"--user-data-dir={directory / 'chrome'}",
                "--dump-dom",
                fixture.as_uri(),
            ],
            capture_output=True,
            text=True,
            timeout=45,
        )
    test.assertEqual(browser.returncode, 0, browser.stderr)
    return browser.stdout
