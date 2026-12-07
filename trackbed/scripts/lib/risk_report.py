"""Run the risk-signals command and validate the report fields Python callers use."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from risk_classification import TriageError

SCHEMA = "trackbed-pr-triage-risk-signals/v1"
LEVELS = ("low", "medium", "high")


def run_risk_report(script: Path, merge_base: str, head: str = "HEAD", *, root: Path | None = None) -> dict[str, Any]:
    """Read the committed range using the command's trusted default policy."""
    result = subprocess.run(
        [sys.executable, str(script.absolute()), "--merge-base", merge_base, "--head", head],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        message = result.stderr.strip()
        if message.startswith("risk-signals: "):
            message = message[len("risk-signals: ") :]
        raise TriageError(message or f"risk-signals exited {result.returncode}")
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise TriageError(f"risk-signals printed malformed JSON: {error}") from error

    if not isinstance(report, dict) or report.get("schema") != SCHEMA:
        raise TriageError(f"risk-signals output does not match {SCHEMA}")
    policy = report.get("policy")
    signals = report.get("signals")
    if (
        report.get("floor") not in LEVELS
        or report.get("hard_floor") not in LEVELS
        or not isinstance(policy, dict)
        or not isinstance(policy.get("ref"), str)
        or not isinstance(report.get("totals"), dict)
        or not isinstance(signals, list)
        or any(not isinstance(signal, dict) or not isinstance(signal.get("id"), str) for signal in signals)
    ):
        raise TriageError(f"risk-signals output does not match {SCHEMA}")
    return report
