"""Check the shared push URL rules and that refusals never repeat the URL."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HELPER = Path(__file__).resolve().parents[2] / "scripts/lib/push_endpoint.py"


class PushEndpointTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="trackbed-push-endpoint-")
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)

    def resolve(self, *urls, options=()):
        pushurls = "".join(f'\tpushurl = "{url}"\n' for url in urls)
        (self.repo / ".git/config").write_text(f'[remote "origin"]\n\turl = {self.repo}\n{pushurls}')
        return subprocess.run(
            [sys.executable, str(HELPER), *options, "origin"],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_returns_the_only_push_url_unchanged(self):
        for url in (
            "https://example.invalid/repo.git",
            "ssh://git@example.invalid/repo.git",
            "git@example.invalid:owner/repo.git",
            "git+ssh://example.invalid/repo.git",
            "FILE:///srv/repo.git",
            "/srv/a@b:c/repo with space.git",
        ):
            for options in ((), ("--strict",)):
                with self.subTest(url=url, options=options):
                    result = self.resolve(url, options=options)
                    self.assertEqual((result.returncode, result.stdout), (0, url + "\n"), result.stderr)

    def test_several_push_urls_are_refused_without_printing_them(self):
        result = self.resolve("https://user:secret-token@example.invalid/a", "https://example.invalid/mirror")
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertEqual(result.stderr, "Remote 'origin' must resolve to exactly one push URL.\n")

    def test_unknown_remote_is_refused_without_printing_it(self):
        remote = "https://user:secret-token@example.invalid/a"
        result = subprocess.run(
            [sys.executable, str(HELPER), remote], cwd=self.repo, capture_output=True, text=True, check=False
        )
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertEqual(result.stderr, "Could not read the push URL of the remote.\n")

    def test_only_strict_mode_refuses_credentials_and_unusual_transports(self):
        for url, reason in (
            ("https://user:secret-token@example.invalid/a", "inline HTTP credentials"),
            ("HTTPS://secret-token@example.invalid/a", "inline HTTP credentials"),
            ("ssh://git:secret-token@example.invalid/a", "credential-bearing data"),
            ("https://example.invalid/a?key=secret-token", "credential-bearing data"),
            ("https://example.invalid/a#secret-token", "credential-bearing data"),
            ("custom://secret-token", "unsupported transport"),
            ("ext::sh -c secret-token", "executable Git remote-helper syntax"),
            ("ext::sh -c secret-token://a", "unsupported transport"),
        ):
            with self.subTest(url=url):
                accepted = self.resolve(url)
                self.assertEqual((accepted.returncode, accepted.stdout), (0, url + "\n"), accepted.stderr)
                refused = self.resolve(url, options=("--strict",))
                self.assertEqual((refused.returncode, refused.stdout), (1, ""))
                self.assertIn(reason, refused.stderr)
                self.assertNotIn("secret-token", refused.stderr)


if __name__ == "__main__":
    unittest.main()
