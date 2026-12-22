from __future__ import annotations

import contextlib
import io
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "check-external-links.py"
links = load_script("check_external_links", SCRIPT_PATH)


class ExternalLinksTest(unittest.TestCase):
    def test_finds_inline_reference_and_bare_links_once_without_their_fragments(self) -> None:
        text = (
            "See [a](https://one.dev/a#top), [again](https://one.dev/a#end), and <https://two.dev/b>.\n"
            'Bare https://three.dev/c. **https://four.dev/d** [t](https://five.dev/e "Title")\n\n'
            "[ref]: https://six.dev/f\n"
        )
        self.assertEqual(
            links.external_links(text),
            [
                "https://one.dev/a",
                "https://two.dev/b",
                "https://three.dev/c",
                "https://four.dev/d",
                "https://five.dev/e",
                "https://six.dev/f",
            ],
        )

    def test_keeps_balanced_parentheses_inside_an_address(self) -> None:
        self.assertEqual(
            links.external_links("([wiki](https://wiki.dev/Lint_(software)))"), ["https://wiki.dev/Lint_(software)"]
        )

    def test_skips_code_and_example_hosts(self) -> None:
        text = (
            "`https://code.dev/x` and ``https://code.dev/`y` ``\n\n"
            "```bash\ncurl https://code.dev/z\n```\n\n   ~~~\n   https://code.dev/w\n   ~~~\n"
            "[a](https://example.com/a) [b](https://docs.example.com) [c](http://localhost:3000) [d](http://127.0.0.1/)\n"
            "[real](https://real.dev)\n"
        )
        self.assertEqual(links.external_links(text), ["https://real.dev"])


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(int(self.path.strip("/")))
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        """Keep the test output clean."""


class FetchTest(unittest.TestCase):
    def setUp(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_port}"

    def test_only_a_missing_page_counts_as_gone(self) -> None:
        for status, answer in (
            (200, links.Answer(gone=False)),
            (404, links.Answer(gone=True, problem="HTTP 404")),
            (410, links.Answer(gone=True, problem="HTTP 410")),
            (403, links.Answer(gone=False, problem="HTTP 403")),
            (503, links.Answer(gone=False, problem="HTTP 503")),
        ):
            with self.subTest(status=status):
                self.assertEqual(links.request(f"{self.base}/{status}"), answer)

    def test_a_refused_connection_is_unchecked_and_an_unknown_host_is_gone(self) -> None:
        with mock.patch.object(links.urllib.request, "urlopen") as urlopen:
            urlopen.side_effect = links.urllib.error.URLError(ConnectionRefusedError("refused"))
            self.assertEqual(links.request("https://a.dev"), links.Answer(gone=False, problem="refused"))
            missing = links.socket.gaierror(links.socket.EAI_NONAME, "not known")
            urlopen.side_effect = links.urllib.error.URLError(missing)
            self.assertEqual(links.request("https://a.dev"), links.Answer(gone=True, problem="unknown host"))
            urlopen.side_effect = TimeoutError("timed out")
            self.assertEqual(links.request("https://a.dev"), links.Answer(gone=False, problem="timed out"))

    def test_asks_again_before_reporting_a_problem(self) -> None:
        answers = [links.Answer(gone=True, problem="HTTP 404"), links.Answer(gone=False)]
        with (
            mock.patch.object(links, "request", side_effect=answers) as request,
            mock.patch.object(links.time, "sleep"),
        ):
            self.assertEqual(links.fetch("https://a.dev"), links.Answer(gone=False))
        self.assertEqual(request.call_count, 2)


class ReportTest(unittest.TestCase):
    def run_main(self, text: str, answers: dict[str, object]) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as directory:
            page = Path(directory) / "page.md"
            page.write_text(text, encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = links.main([str(page)], answers.__getitem__)
        return status, output.getvalue()

    def test_fails_only_for_dead_links_and_names_the_page(self) -> None:
        text = "[a](https://a.dev) [b](https://b.dev) [c](https://c.dev)\n"
        fine = links.Answer(gone=False)
        blocked = links.Answer(gone=False, problem="HTTP 403")
        dead = links.Answer(gone=True, problem="HTTP 404")

        status, output = self.run_main(text, {"https://a.dev": fine, "https://b.dev": blocked, "https://c.dev": fine})
        self.assertEqual(status, 0)
        self.assertIn("page.md: https://b.dev (HTTP 403)", output)

        status, output = self.run_main(text, {"https://a.dev": fine, "https://b.dev": blocked, "https://c.dev": dead})
        self.assertEqual(status, 1)
        self.assertRegex(output, r"Dead links:\n  \S*page\.md: https://c\.dev \(HTTP 404\)\n")

    def test_requests_an_address_once_and_reports_it_for_every_page(self) -> None:
        asked: list[str] = []

        def ask(url: str) -> object:
            asked.append(url)
            return links.Answer(gone=True, problem="HTTP 404")

        dead, unchecked = links.check_links({"a.md": "https://x.dev", "b.md": "https://x.dev"}, ask)
        self.assertEqual(asked, ["https://x.dev"])
        self.assertEqual(dead, ["a.md: https://x.dev (HTTP 404)", "b.md: https://x.dev (HTTP 404)"])
        self.assertEqual(unchecked, [])

    def test_an_unreadable_page_is_a_usage_error(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(links.main(["/nonexistent/page.md"]), 2)

    def test_checks_the_readme_and_guides_but_not_decision_records(self) -> None:
        names = {path.relative_to(links.REPO_ROOT).as_posix() for path in links.default_pages(links.REPO_ROOT)}
        self.assertLessEqual({"README.md", "CONTRIBUTING.md", "trackbed/docs/mcp-servers.md"}, names)
        self.assertFalse([name for name in names if "/decisions/" in name])


if __name__ == "__main__":
    unittest.main()
