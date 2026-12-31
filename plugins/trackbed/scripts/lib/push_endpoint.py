"""Resolve the one URL that a push to a remote uses. Errors never repeat the URL because it may hold credentials."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from review_process import run  # noqa: E402

LOCAL_TIMEOUT = 60
HTTP = frozenset({"http", "https"})
TRANSPORTS = HTTP | {"ssh", "git", "file", "ftp", "ftps", "git+ssh", "ssh+git"}


def push_endpoint(remote: str, *, strict: bool = False) -> str:
    """Return the remote's only push URL or raise ValueError.

    Callers that show the URL or keep it outside a private file pass `strict`, which also refuses embedded
    credentials, unknown transports, and remote-helper syntax that runs a command.
    """
    result = run(["git", "remote", "get-url", "--push", "--all", "--", remote], LOCAL_TIMEOUT)
    if result.returncode:
        # Git's error and a remote given as a URL can both contain credentials, so name neither.
        raise ValueError("Could not read the push URL of the remote.")
    urls = [url for url in result.stdout.decode("utf-8", "surrogateescape").split("\n") if url]
    if len(urls) != 1:
        raise ValueError(f"Remote '{remote}' must resolve to exactly one push URL.")
    if strict:
        require_plain_url(remote, urls[0])
    return urls[0]


def require_plain_url(remote: str, url: str) -> None:
    subject = f"Remote '{remote}' push URL"
    scheme, separator, rest = url.partition("://")
    if not separator:
        if "::" in url:
            raise ValueError(
                f"{subject} must not use executable Git remote-helper syntax; "
                "use a standard HTTPS, SSH, Git, FTP, file, or local-path endpoint instead."
            )
        return
    if scheme.lower() not in TRANSPORTS:
        raise ValueError(
            f"{subject} uses an unsupported transport; use a standard HTTPS, SSH, Git, FTP, or file URL instead."
        )
    userinfo = rest.partition("/")[0].rpartition("@")[0]
    if userinfo and scheme.lower() in HTTP:
        raise ValueError(
            f"{subject} must not contain inline HTTP credentials; use a credential manager or SSH instead."
        )
    if ":" in userinfo or "?" in rest or "#" in rest:
        raise ValueError(
            f"{subject} contains credential-bearing data that cannot be retained safely; "
            "use a credential manager or SSH instead."
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("remote")
    parser.add_argument("--strict", action="store_true", help="also refuse credentials and unusual transports")
    args = parser.parse_args()
    try:
        endpoint = push_endpoint(args.remote, strict=args.strict)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    sys.stdout.buffer.write(endpoint.encode("utf-8", "surrogateescape") + b"\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
