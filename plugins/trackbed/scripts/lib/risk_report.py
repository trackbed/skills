"""Run the risk-signals command and validate the report fields Python callers use."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Literal, TypedDict, cast

from risk_classification import TriageError

SCHEMA = "trackbed-pr-triage-risk-signals/v1"
RiskLevel = Literal["low", "medium", "high"]
LEVELS: tuple[RiskLevel, ...] = ("low", "medium", "high")
# How much review each risk floor gets, lightest first. Review convergence and code review share this mapping.
PROFILES = ("light", "balanced", "full")
FLOOR_PROFILES: dict[RiskLevel, str] = {"low": "light", "medium": "balanced", "high": "full"}


class RiskRange(TypedDict):
    merge_base: str
    head: str


class RiskPolicySource(TypedDict):
    """The policy file, the trusted revision it was read from, and how reading it went."""

    path: str
    ref: str
    rev: str
    status: str
    error: str | None


class RiskSignal(TypedDict):
    """One signal that fired. `count` includes evidence dropped from the capped `evidence` list."""

    id: str
    level: RiskLevel
    discountable: bool
    count: int
    evidence: list[str]


class RiskTotals(TypedDict):
    files: int
    added: int
    deleted: int
    code_files: int
    code_lines: int
    kinds: dict[str, int]


class _RiskFileCounts(TypedDict):
    path: str
    status: str
    kind: str
    added: int
    deleted: int


class RiskFile(_RiskFileCounts, total=False):
    """One changed file. The optional markers are present only when set."""

    old_path: str
    submodule: bool
    binary: bool


class RiskReport(TypedDict):
    """The JSON document that risk-signals.py prints."""

    schema: str
    range: RiskRange
    policy: RiskPolicySource
    floor: RiskLevel
    hard_floor: RiskLevel
    totals: RiskTotals
    signals: list[RiskSignal]
    files: list[RiskFile]


def run_risk_report(
    script: Path,
    merge_base: str,
    head: str = "HEAD",
    *,
    root: Path | None = None,
    policy_rev: str | None = None,
    timeout: float | None = None,
) -> RiskReport:
    """Read the committed range under the policy at a trusted revision, or the command's trusted default policy.

    Raises TriageError when the command fails, or when the schema, floors, policy ref, totals, or signal ids are
    missing or malformed. The other fields are returned unchecked. Launch failures and an expired timeout keep
    their native exceptions, OSError and subprocess.TimeoutExpired.
    """
    command = [sys.executable, str(script.absolute()), "--merge-base", merge_base, "--head", head]
    if policy_rev is not None:
        command += ["--policy-rev", policy_rev]
    result = subprocess.run(command, cwd=root, text=True, capture_output=True, check=False, timeout=timeout)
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
    return cast(RiskReport, report)
