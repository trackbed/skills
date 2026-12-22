#!/usr/bin/env python3
"""Check or write the frontmatter manifest that the Codex converter reads.

The manifest holds every skill's, agent's, and legacy command's decoded
frontmatter, keyed by the component's path under the plugin root. Each entry
also records the SHA-256 of its frontmatter text, so the converter can tell
when an entry no longer matches its source. The contract linter's parser in
lib/skill_frontmatter.py decodes the values.

By default this command checks the committed manifest. Pass --write to update
it, or --stdout to print a manifest for the given component files (or every
discovered component) without touching the committed one. Components are the
SKILL.md files under skills/ and the Markdown files under agents/ and commands/.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import TypedDict

from lint_skill_contracts.frontmatter import frontmatter_block, frontmatter_values, read_frontmatter_source
from lint_skill_contracts.io import JsonObject

MANIFEST_RELATIVE_PATH = Path("docs/frontmatter-manifest.json")
GENERATOR = "trackbed/scripts/generate-frontmatter-manifest.py"
DEFAULT_PLUGIN_ROOT = Path(__file__).resolve().parent.parent


class ManifestEntry(TypedDict):
    frontmatter_sha256: str
    frontmatter: JsonObject


def parse_cli(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check or write the component frontmatter manifest")
    parser.add_argument(
        "--plugin-root",
        type=Path,
        default=DEFAULT_PLUGIN_ROOT,
        help="Plugin root. Defaults to the plugin that contains this script.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Check the committed manifest. This is the default.")
    mode.add_argument("--write", action="store_true", help="Write the committed manifest.")
    mode.add_argument("--stdout", action="store_true", help="Print a manifest instead of checking or writing one.")
    parser.add_argument(
        "files",
        nargs="*",
        help="With --stdout, component files relative to the plugin root. Defaults to every discovered component.",
    )
    args = parser.parse_args(argv)
    if args.files and not args.stdout:
        parser.error("component files are only accepted with --stdout")
    return args


def discover_components(plugin_root: Path) -> list[str]:
    paths = [*plugin_root.glob("skills/**/SKILL.md"), *plugin_root.glob("agents/**/*.md")]
    paths += plugin_root.glob("commands/**/*.md")
    return sorted({path.relative_to(plugin_root).as_posix() for path in paths if path.is_file()})


def manifest_entry(text: str) -> ManifestEntry:
    block = frontmatter_block(text) or ""
    return {
        "frontmatter_sha256": hashlib.sha256(block.encode("utf-8")).hexdigest(),
        "frontmatter": frontmatter_values(text),
    }


def render_manifest(plugin_root: Path, components: list[str]) -> str:
    entries = {}
    for relative in sorted(set(components)):
        try:
            entries[relative] = manifest_entry(read_frontmatter_source(plugin_root / relative))
        except ValueError as error:
            raise ValueError(f"{relative}: {error}") from error
    document = {"generated_by": GENERATOR, "components": entries}
    return json.dumps(document, indent=2, allow_nan=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = parse_cli(argv)
    plugin_root = args.plugin_root.resolve()
    if args.stdout:
        sys.stdout.write(render_manifest(plugin_root, args.files or discover_components(plugin_root)))
        return 0

    rendered = render_manifest(plugin_root, discover_components(plugin_root))
    manifest_path = plugin_root / MANIFEST_RELATIVE_PATH
    shown_path = f"{plugin_root.name}/{MANIFEST_RELATIVE_PATH.as_posix()}"
    current = manifest_path.read_text(encoding="utf-8") if manifest_path.is_file() else None
    if args.write:
        if current == rendered:
            print("frontmatter manifest is in sync.")
            return 0
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(rendered, encoding="utf-8")
        print(f"updated {shown_path}.")
        return 0
    if current != rendered:
        root_option = "" if plugin_root == DEFAULT_PLUGIN_ROOT else f" --plugin-root {plugin_root}"
        print("frontmatter manifest check failed:")
        print(f"run python3 {GENERATOR}{root_option} --write to sync {shown_path}")
        return 1
    print("frontmatter manifest is in sync.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
