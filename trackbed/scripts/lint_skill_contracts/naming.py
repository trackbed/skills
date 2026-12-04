"""Invocable names for shipped components.

Skill and agent frontmatter use unqualified names. Claude Code and Codex add
the plugin name at load time, so users and models invoke shipped skills and
agents as ``trackbed:<name>``.
"""

from __future__ import annotations

PLUGIN_NAMESPACE = "trackbed"


def qualified_name(name: str) -> str:
    """Return the invocable ``trackbed:<name>`` form of a frontmatter name."""
    return f"{PLUGIN_NAMESPACE}:{name}"
