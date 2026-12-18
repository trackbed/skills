#!/usr/bin/env python3
"""Generate or check the deterministic risk line in a Pull Request description."""

import argparse
import sys
from pathlib import Path

PLUGIN_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(PLUGIN_SCRIPTS / "lib"))
from risk_classification import TriageError  # noqa: E402
from risk_report import run_risk_report  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--merge-base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--check-body", type=Path, help="report the expected line only when an existing line drifts")
    args = parser.parse_args()
    try:
        existing = []
        if args.check_body is not None:
            existing = [
                line for line in args.check_body.read_text(encoding="utf-8").splitlines() if line.startswith("Risk:")
            ]
            if not existing:
                return 0
        report = run_risk_report(PLUGIN_SCRIPTS / "risk-signals.py", args.merge_base, args.head)
        ids = ", ".join(signal["id"] for signal in report["signals"])
        details = f"signals: {ids}" if ids else "no signals"
        expected = f"Risk: {report['floor']} ({details})"
        if existing != [expected]:
            print(expected)
    except (OSError, ValueError, TriageError) as error:
        print(f"Risk assessment unavailable: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
