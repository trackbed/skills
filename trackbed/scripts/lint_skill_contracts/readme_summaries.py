from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import replace
from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from .readme import AgentReference, SkillReference

SUMMARY_FIELD = "trackbed-summary"
_SUMMARY_LINE = re.compile(rf"^{SUMMARY_FIELD}:.*\n", re.MULTILINE)

SummarizedReference = TypeVar("SummarizedReference", "SkillReference", "AgentReference")


def frontmatter_summary(frontmatter: Mapping[str, object]) -> str:
    summary = frontmatter.get(SUMMARY_FIELD)
    return summary.strip() if isinstance(summary, str) else ""


def without_summary(text: str) -> str:
    """Drop the summary line, which no host loads as instructions, so size budgets ignore it."""
    return _SUMMARY_LINE.sub("", text, count=1)


def readme_summaries_configured(config: Mapping[str, object]) -> bool:
    return "max_summary_chars" in config


def apply_readme_summaries(
    label: str,
    component_type: str,
    references: dict[str, SummarizedReference],
    config: Mapping[str, object],
    failures: list[str],
) -> dict[str, SummarizedReference]:
    """Swap each component's README description for the summary in its frontmatter.

    The README shows a short human summary, while the full routing description
    is written for the model. Setting ``max_summary_chars`` requires a summary
    from every component; without it, the README keeps the full description.
    """
    if not readme_summaries_configured(config):
        return references
    max_chars = config["max_summary_chars"]
    if not isinstance(max_chars, int) or isinstance(max_chars, bool) or max_chars <= 0:
        failures.append(f"{label}: max_summary_chars must be a positive integer")
        return references

    summarized: dict[str, SummarizedReference] = {}
    for name, reference in references.items():
        if not reference.summary:
            failures.append(f"{label}: {component_type} {name!r} has no {SUMMARY_FIELD} in its frontmatter")
            summarized[name] = reference
            continue
        if len(reference.summary) > max_chars:
            failures.append(
                f"{label}: {SUMMARY_FIELD} for {name!r} is {len(reference.summary)} chars, exceeds {max_chars}"
            )
        summarized[name] = replace(reference, description=reference.summary)
    return summarized
