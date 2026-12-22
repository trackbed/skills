#!/usr/bin/env python3
"""Report external links in the README and the guides whose target no longer exists.

  python3 check-external-links.py [path-to-page.md ...]

With no paths it checks README.md, CONTRIBUTING.md, and the Markdown under
trackbed/docs/, except the decision records, which describe a point in time.
Links inside code are examples and are skipped, and so are example.com and
localhost addresses.

Exit 1 lists the links that answer "not found" or whose host does not exist.
Every other failure, such as a timeout or a site that refuses automated
requests, is printed as unchecked and does not change the exit status, because
it says nothing about the page. Exit 2 means a named page could not be read.

The docs-links.yml workflow runs this once a week. It needs the network, so it is
not part of `make verify`.
"""

from __future__ import annotations

import re
import socket
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urldefrag, urlsplit

REPO_ROOT = Path(__file__).resolve().parents[2]
FENCED_CODE = re.compile(r"^ *(`{3,}|~{3,}).*?^ *\1[`~]*[ \t]*$", re.M | re.S)
INLINE_CODE = re.compile(r"(`+)(?!`).+?(?<!`)\1(?!`)", re.S)
LINK = re.compile(r"""https?://(?:[^\s<>()"'`\]]|\([^\s<>()]*\))+""")
EXAMPLE_HOST = re.compile(r"(?:^|\.)example\.(?:com|org|net)$|^localhost$|^127\.|\.(?:test|invalid)$")
GONE = frozenset({404, 410})
WORKERS = 8
TIMEOUT_SECONDS = 20
RETRY_DELAY_SECONDS = 3
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; link-check)", "Accept": "*/*"}


class Answer(NamedTuple):
    """What one request showed. `gone` is true only when the target certainly does not exist."""

    gone: bool
    problem: str = ""


Fetch = Callable[[str], Answer]


def external_links(text: str) -> list[str]:
    """The distinct external addresses in a page, without fragments, in the order they appear."""
    prose = INLINE_CODE.sub("", FENCED_CODE.sub("", text))
    found: dict[str, None] = {}
    for match in LINK.finditer(prose):
        url = urldefrag(match[0].rstrip(".,;:!?*_"))[0]
        if not EXAMPLE_HOST.search(urlsplit(url).hostname or ""):
            found.setdefault(url)
    return list(found)


def request(url: str) -> Answer:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=TIMEOUT_SECONDS):
            return Answer(gone=False)
    except urllib.error.HTTPError as error:
        return Answer(error.code in GONE, f"HTTP {error.code}")
    except urllib.error.URLError as error:
        unknown_host = isinstance(error.reason, socket.gaierror) and error.reason.errno == socket.EAI_NONAME
        return Answer(unknown_host, "unknown host" if unknown_host else str(error.reason))
    except (OSError, ValueError) as error:
        return Answer(gone=False, problem=str(error) or type(error).__name__)


def fetch(url: str) -> Answer:
    """Ask twice before reporting any problem, so that one bad moment does not count."""
    answer = request(url)
    if answer.problem:
        time.sleep(RETRY_DELAY_SECONDS)
        answer = request(url)
    return answer


def check_links(pages: Mapping[str, str], ask: Fetch) -> tuple[list[str], list[str]]:
    """Request each distinct address once. Returns the dead links and the unchecked ones, by page."""
    found = {page: external_links(text) for page, text in pages.items()}
    urls = list(dict.fromkeys(url for links in found.values() for url in links))
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        answers = dict(zip(urls, pool.map(ask, urls), strict=True))
    dead: list[str] = []
    unchecked: list[str] = []
    for page, links in found.items():
        for url in links:
            answer = answers[url]
            if answer.problem:
                (dead if answer.gone else unchecked).append(f"{page}: {url} ({answer.problem})")
    return dead, unchecked


def default_pages(root: Path) -> list[Path]:
    docs = root / "trackbed" / "docs"
    guides = (path for path in sorted(docs.rglob("*.md")) if "decisions" not in path.relative_to(docs).parts)
    return [root / "README.md", root / "CONTRIBUTING.md", *guides]


def page_name(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix() if path.is_relative_to(REPO_ROOT) else str(path)


def main(arguments: Iterable[str], ask: Fetch = fetch) -> int:
    paths = [Path(argument).resolve() for argument in arguments] or default_pages(REPO_ROOT)
    try:
        pages = {page_name(path): path.read_text(encoding="utf-8") for path in paths}
    except (OSError, UnicodeDecodeError) as error:
        print(f"check-external-links: {error}", file=sys.stderr)
        return 2
    dead, unchecked = check_links(pages, ask)
    if unchecked:
        print("Could not check:", *unchecked, sep="\n  ")
    if dead:
        print("Dead links:", *dead, sep="\n  ")
        return 1
    print(f"No dead external links in {len(pages)} pages.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
