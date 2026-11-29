"""Run one unittest discovery root and accumulate its trace counts."""

import argparse
import os
import sysconfig
import trace
import unittest
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--counts", type=Path, required=True)
    parser.add_argument("--coverdir", required=True)
    parser.add_argument("--pattern", required=True)
    parser.add_argument("--summary", action="store_true")
    parser.add_argument("test_dir")
    args = parser.parse_args()

    stdlib = {sysconfig.get_path(name) for name in ("stdlib", "platstdlib")}
    # Trace can see resolved paths even when sysconfig returns symlinks.
    ignoredirs = sorted(stdlib | {os.path.realpath(path) for path in stdlib})
    tracer = trace.Trace(
        count=1,
        trace=0,
        ignoredirs=ignoredirs,
        infile=str(args.counts) if args.counts.exists() else None,
        outfile=str(args.counts),
    )
    argv = ["unittest", "discover", "-s", args.test_dir, "-p", args.pattern]
    # runctx traces worker threads. Handle unittest's exit outside the trace CLI.
    try:
        tracer.runctx("unittest.main(module=None, argv=argv)", {"unittest": unittest, "argv": argv})
    except SystemExit as status:
        if status.code:
            raise
    tracer.results().write_results(show_missing=args.summary, summary=args.summary, coverdir=args.coverdir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
