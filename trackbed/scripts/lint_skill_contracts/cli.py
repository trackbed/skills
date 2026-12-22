from __future__ import annotations

import argparse
from pathlib import Path

from .checks import run, run_single_skill
from .checks.types import CheckResult
from .io import load_registry
from .warning_comparison import compare_contract_warnings


def add_arguments(parser: argparse.ArgumentParser, defaults: argparse.Namespace) -> argparse.ArgumentParser:
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=defaults.repo_root,
        help="Repository root. Defaults to two directories above this script.",
    )
    parser.add_argument(
        "--registry",
        type=Path,
        default=defaults.registry,
        help="Path to synced-contracts.yaml.",
    )
    parser.add_argument(
        "--skill",
        type=Path,
        help=(
            "Check only this SKILL.md's frontmatter and line budget, skipping every "
            "repository-wide check and burndown warning. Used by the skill-edit hook."
        ),
    )
    parser.add_argument(
        "--all-warnings",
        action="store_true",
        help="List every warning, not only those that are new or worse than the reviewed snapshot.",
    )
    return parser


def parse_cli() -> argparse.Namespace:
    script_dir = Path(__file__).resolve().parent.parent
    defaults = argparse.Namespace(
        repo_root=script_dir.parent.parent,
        registry=script_dir / "synced-contracts.yaml",
    )
    parser = argparse.ArgumentParser(description="Lint copied skill contracts")
    return add_arguments(parser, defaults).parse_args()


def selected_warnings(root: Path, result: CheckResult, *, show_all: bool) -> list[str]:
    """Print how the warnings compare with the reviewed snapshot and return the ones to list.

    Normally those are the regressions. Without a usable snapshot nothing can be called unchanged, so all are listed.
    """
    warnings = result.warnings + result.overflow
    try:
        comparison = compare_contract_warnings(root, warnings)
    except (OSError, ValueError) as error:
        print(f"Warning comparison unavailable: {error}")
        return warnings
    if result.failures:
        # A failed check may have skipped inputs, so a missing warning is not necessarily resolved.
        comparison.counts.pop("resolved")
    print(comparison.summary())
    if show_all:
        return warnings
    if len(comparison.regressions) < len(warnings):
        print(f"Run with --all-warnings to list all {len(warnings)}.")
    return comparison.regressions


def main() -> int:
    args = parse_cli()
    root = args.repo_root.resolve()
    registry = load_registry(args.registry.resolve())
    if args.skill is not None:
        result = run_single_skill(root, registry, args.skill.resolve())
        warnings = result.warnings
    else:
        result = run(root, registry)
        warnings = selected_warnings(root, result, show_all=args.all_warnings)
    if warnings:
        print("skill contract lint warnings:")
        for warning in warnings:
            print(f"::warning::{warning}")
    if result.failures:
        print("skill contract lint failed:")
        for failure in result.failures:
            print(f"::error::{failure}")
        return 1
    print("skill contract lint passed.")
    return 0
