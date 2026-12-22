from __future__ import annotations

from ..readme import check_component_syncs
from .types import CheckResult, LintContext


def check_readme_skill_sync(context: LintContext) -> CheckResult:
    result = CheckResult()
    check_component_syncs(
        context.root,
        context.registry,
        context.schema,
        result.failures,
    )
    return result
