#!/usr/bin/env python3
"""Synchronize generated component reference output from component sources.

By default this command checks whether the README component rows and the
compact component catalog match the skill and agent metadata in the frontmatter
manifest, the hook manifest entries, and the README summaries registered in
synced-contracts.yaml. Pass --write to update both in place.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from lint_skill_contracts.catalog import render_component_catalog
from lint_skill_contracts.io import load_json_object, load_registry
from lint_skill_contracts.readme import readme_relative_for_component_sync, render_readme_component_sync


def parse_cli() -> argparse.Namespace:
    script_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Check or sync generated component reference output")
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=script_dir.parent.parent,
        help="Repository root. Defaults to two directories above this script.",
    )
    parser.add_argument(
        "--registry",
        type=Path,
        default=script_dir / "synced-contracts.yaml",
        help="Path to synced-contracts.yaml.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="Check generated output without writing. This is the default.",
    )
    mode.add_argument(
        "--write",
        action="store_true",
        help="Write generated README rows and the component catalog.",
    )
    return parser.parse_args()


def report_failures(header: str, failures: list[str]) -> None:
    print(header)
    for failure in failures:
        print(f"::error::{failure}")


def read_if_present(path: Path) -> str | None:
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")


def main() -> int:
    """Check or write the README rows and the component catalog, returning 1 for stale or invalid output.

    Both are rendered before either is written, so invalid source metadata changes no file.
    """
    args = parse_cli()
    root = args.repo_root.resolve()
    registry_path = args.registry.resolve()
    registry = load_registry(registry_path)

    failures: list[str] = []
    readme_relative = readme_relative_for_component_sync(registry, failures)
    if failures or readme_relative is None:
        report_failures(
            "component reference sync failed:",
            failures or ["component reference sync did not produce rendered content"],
        )
        return 1

    manifest: dict[str, object] | None = None
    if "readme_skill_sync" in registry or "readme_agent_sync" in registry:
        manifest_path = root / "trackbed/docs/frontmatter-manifest.json"
        components = load_json_object(manifest_path, "frontmatter manifest").get("components")
        if not isinstance(components, dict):
            report_failures("component reference sync failed:", [f"{manifest_path}: missing components object"])
            return 1
        manifest = components

    rendered, failures = render_readme_component_sync(root, registry, manifest=manifest)
    if failures or rendered is None:
        report_failures(
            "component reference sync failed:",
            failures or ["component reference sync did not produce rendered content"],
        )
        return 1
    readme_path = (root / readme_relative).resolve()
    current = readme_path.read_text(encoding="utf-8")

    catalog_relative, catalog_rendered, catalog_failures = render_component_catalog(root, registry, manifest=manifest)
    if catalog_failures:
        report_failures("component reference sync failed:", catalog_failures)
        return 1

    catalog_path = None
    catalog_current = None
    if catalog_relative is not None and catalog_rendered is not None:
        catalog_path = (root / catalog_relative).resolve()
        catalog_current = read_if_present(catalog_path)

    if args.write:
        updated: list[str] = []
        if current != rendered:
            readme_path.write_text(rendered, encoding="utf-8")
            updated.append(f"{readme_relative} component reference rows")
        if catalog_path is not None and catalog_current != catalog_rendered:
            catalog_path.parent.mkdir(parents=True, exist_ok=True)
            catalog_path.write_text(catalog_rendered, encoding="utf-8")
            updated.append(f"{catalog_relative} component catalog")
        if not updated:
            print("component reference docs are in sync.")
        for target in updated:
            print(f"updated {target}.")
        return 0

    stale: list[str] = []
    if current != rendered:
        stale.append(str(readme_relative))
    if catalog_relative is not None and catalog_path is not None and catalog_current != catalog_rendered:
        stale.append(catalog_relative)
    if stale:
        print("component reference sync check failed:")
        for target in stale:
            print(f"run python3 trackbed/scripts/generate-component-reference.py --write to sync {target}")
        return 1

    print("component reference docs are in sync.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
