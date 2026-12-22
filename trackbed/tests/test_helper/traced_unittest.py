"""Run one unittest discovery under `trace` and save its line counts."""

import argparse
import os
import pickle
import sysconfig
import trace
import unittest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--counts", required=True, help="file that receives the pickled line counts")
    parser.add_argument("--pattern", required=True)
    parser.add_argument("test_dir")
    args = parser.parse_args()

    stdlib = {sysconfig.get_path(name) for name in ("stdlib", "platstdlib")}
    # Trace can see resolved paths even when sysconfig returns symlinks.
    ignoredirs = sorted(stdlib | {os.path.realpath(path) for path in stdlib})
    tracer = trace.Trace(count=1, trace=0, ignoredirs=ignoredirs)
    argv = ["unittest", "discover", "-s", args.test_dir, "-p", args.pattern]
    # runctx traces worker threads. Handle unittest's exit outside the trace CLI.
    try:
        tracer.runctx("unittest.main(module=None, argv=argv)", {"unittest": unittest, "argv": argv})
    except SystemExit as status:
        if status.code:
            raise
    results = tracer.results()
    # The format trace.CoverageResults(infile=...) reads. write_results would also write source listings,
    # which only the merged report needs.
    with open(args.counts, "wb") as output:
        pickle.dump((results.counts, results.calledfuncs, results.callers), output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
