"""Read the protected branches that resolve-branch-roles.sh reports."""

from __future__ import annotations

import json
import os
from pathlib import Path

from json_values import object_value, string_list_field
from review_process import run, tail

RESOLVE_BRANCH_ROLES = Path(__file__).resolve().parents[1] / "resolve-branch-roles.sh"


def read_protected_branches(*flags: str, timeout: float, cwd: str | os.PathLike[str] | None = None) -> frozenset[str]:
    """Return the branch names, or raise ValueError with the reason when the script reports no usable list."""
    result = run([str(RESOLVE_BRANCH_ROLES), *flags], timeout, cwd=cwd)
    if result.returncode != 0:
        raise ValueError(tail(result.stderr) or f"resolve-branch-roles.sh exited {result.returncode}")
    malformed = "resolve-branch-roles.sh returned malformed protected branches"
    try:
        names = string_list_field(object_value(json.loads(result.stdout), "branch roles"), "protected_branches")
    except ValueError as error:
        raise ValueError(malformed) from error
    if not names or not all(names):
        raise ValueError(malformed)
    return frozenset(names)
