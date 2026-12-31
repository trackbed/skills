"""Read Pull Request targets before either review workflow decides what a reply authorizes."""

from __future__ import annotations

import re

SEPARATORS = re.compile(r'[\s,;:&+!"()]+')

# Match qualified references as a unit so digits in a repository name aren't
# additional targets and its words can't supply an action or review event.
TOKEN = re.compile(
    r"https?://github\.com/(?P<url_repo>[\w.-]+/[\w.-]+)/pull/(?P<url_pr>\d+)\b"
    r"(?:/(?:files|commits|checks)\b)?/?(?![\w/?#-])"
    r"|(?P<ref_repo>[\w.-]+/[\w.-]+)#(?P<ref_pr>\d+)\b"
    r"|(?<!\w)(?:(?P<label>prs?|pull\s+requests?)\s*)?(?:#\s*)?(?P<pr>\d+)\b"
    r"|[^\W\d_]+(?:[-_]+[^\W\d_]+)*"
    rf"|{SEPARATORS.pattern}"
    r"|(?P<other>.)",
    re.IGNORECASE,
)


def parse_review_reply(reply: str, repo: str) -> tuple[str, list[str]]:
    """Return the request with targets replaced by #, and each number in order."""
    words: list[str] = []
    numbers: list[str] = []
    # Remove periods only in final punctuation, never between range endpoints.
    reply = reply.rstrip().rstrip('.,;:&+!"() \t\n\r')
    for token in TOKEN.finditer(reply):
        other = token["url_repo"] or token["ref_repo"]
        if other and other.casefold() != repo.casefold():
            raise ValueError(f"the reply names another repository ({other})")
        number = token["url_pr"] or token["ref_pr"] or token["pr"]
        if number:
            numbers.append(number)
            if token["label"]:
                words.append(token["label"])
            words.append(" # ")
        elif token["other"]:
            raise ValueError(f"cannot read the reply at {reply[token.start() : token.start() + 20]!r}")
        else:
            # Keep punctuation intact for the direct checker's event patterns.
            words.append(token[0])
    return "".join(words), numbers
