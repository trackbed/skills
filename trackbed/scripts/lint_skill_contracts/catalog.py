from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TypedDict

from .io import read_text, resolve
from .readme import (
    FrontmatterEntries,
    agent_source_directory,
    load_agent_references,
    load_hook_references,
    load_skill_references,
    skill_source_directory,
)
from .registry_types import Registry
from .schema import ContractSchema, load_contract_schema

LABEL = "component catalog"
INVALID_CATALOG_SECTION = f"{LABEL}: component_catalog must be an object"
DEFAULT_CATALOG_PATH = "trackbed/docs/component-catalog.json"
DEFAULT_GENERATOR = "trackbed/scripts/generate-component-reference.py"
DEFAULT_CANONICAL_REFERENCE = "README.md"

# The catalog is navigation metadata generated one way from the same component
# sources the README rows use. It reads its source directories from the README
# sync configs so it can never become a second place to declare components.
REQUIRED_SYNC_CONFIGS = ("readme_skill_sync", "readme_agent_sync", "readme_hook_sync")


class CatalogEntry(TypedDict):
    name: str
    path: str


class SkillCatalogEntry(CatalogEntry):
    invocation: str


class HookCatalogEntry(CatalogEntry):
    event: str


class ComponentCatalog(TypedDict):
    """The rendered document. The first two values come from the registry unchecked."""

    generated_by: object
    canonical_reference: object
    skills: list[SkillCatalogEntry]
    agents: list[CatalogEntry]
    hooks: list[HookCatalogEntry]


def catalog_relative_path(config: Mapping[str, object]) -> str:
    path = config.get("path", DEFAULT_CATALOG_PATH)
    return path if isinstance(path, str) and path else DEFAULT_CATALOG_PATH


def sync_configs(registry: Registry) -> dict[str, Mapping[str, object]]:
    configs = {key: registry.get(key) for key in REQUIRED_SYNC_CONFIGS}
    return {key: config for key, config in configs.items() if isinstance(config, dict)}


def skill_catalog_entries(
    root: Path,
    config: Mapping[str, object],
    schema: ContractSchema | None,
    failures: list[str],
    manifest: FrontmatterEntries | None = None,
) -> list[SkillCatalogEntry]:
    skills_relative = skill_source_directory(config, failures)
    if skills_relative is None:
        return []
    references = load_skill_references(root, skills_relative, failures, schema, manifest=manifest)
    return [
        {
            "name": name,
            "invocation": references[name].invocation,
            "path": f"{skills_relative}/{references[name].source_name}/SKILL.md",
        }
        for name in sorted(references)
    ]


def agent_catalog_entries(
    root: Path,
    config: Mapping[str, object],
    failures: list[str],
    manifest: FrontmatterEntries | None = None,
) -> list[CatalogEntry]:
    agents_relative = agent_source_directory(config, failures)
    if agents_relative is None:
        return []
    references = load_agent_references(root, agents_relative, failures, manifest=manifest)
    return [
        {"name": name, "path": f"{agents_relative}/{references[name].source_name}.md"} for name in sorted(references)
    ]


def hook_catalog_entries(
    root: Path,
    config: Mapping[str, object],
    failures: list[str],
) -> list[HookCatalogEntry]:
    references = load_hook_references(root, config, failures)
    return [
        {
            "name": name,
            "event": references[name].event,
            "path": references[name].path,
        }
        for name in sorted(references)
    ]


def check_catalog_entry_paths(
    root: Path,
    relative: str,
    entries: Sequence[CatalogEntry],
    failures: list[str],
) -> None:
    for entry in entries:
        if not resolve(root, entry["path"]).is_file():
            failures.append(f"{LABEL}: {relative} would document {entry['name']!r} at missing path {entry['path']}")


def component_catalog_document(
    root: Path,
    registry: Registry,
    schema: ContractSchema | None,
    failures: list[str],
    manifest: FrontmatterEntries | None = None,
) -> ComponentCatalog | None:
    """Build the catalog, or return None once any failure is recorded, so a partial one is never rendered."""
    config = registry["component_catalog"]
    if not isinstance(config, dict):
        failures.append(INVALID_CATALOG_SECTION)
        return None
    relative = catalog_relative_path(config)
    configs = sync_configs(registry)
    missing = [key for key in REQUIRED_SYNC_CONFIGS if key not in configs]
    if missing:
        failures.append(
            f"{LABEL}: {relative} is generated from README sync metadata; registry is missing {', '.join(missing)}"
        )
        return None

    document: ComponentCatalog = {
        "generated_by": config.get("generated_by", DEFAULT_GENERATOR),
        "canonical_reference": config.get("canonical_reference", DEFAULT_CANONICAL_REFERENCE),
        "skills": skill_catalog_entries(root, configs["readme_skill_sync"], schema, failures, manifest),
        "agents": agent_catalog_entries(root, configs["readme_agent_sync"], failures, manifest),
        "hooks": hook_catalog_entries(root, configs["readme_hook_sync"], failures),
    }
    if failures:
        return None

    sections: tuple[Sequence[CatalogEntry], ...] = (document["skills"], document["agents"], document["hooks"])
    for entries in sections:
        check_catalog_entry_paths(root, relative, entries, failures)
    if failures:
        return None
    return document


def render_component_catalog_text(document: ComponentCatalog) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def render_component_catalog(
    root: Path,
    registry: Registry,
    schema: ContractSchema | None = None,
    *,
    manifest: FrontmatterEntries | None = None,
) -> tuple[str | None, str | None, list[str]]:
    """Render the compact catalog as (relative path, text, failures).

    Returns ``(None, None, [])`` when the registry does not configure a catalog.
    """
    if "component_catalog" not in registry:
        return None, None, []
    config = registry["component_catalog"]
    if not isinstance(config, dict):
        return None, None, [INVALID_CATALOG_SECTION]

    failures: list[str] = []
    if schema is None:
        schema = load_contract_schema(root, registry, failures)
    relative = catalog_relative_path(config)
    document = component_catalog_document(root, registry, schema, failures, manifest)
    if document is None:
        return relative, None, failures
    return relative, render_component_catalog_text(document), failures


def check_component_catalog_drift(
    root: Path,
    registry: Registry,
    schema: ContractSchema | None,
    failures: list[str],
) -> None:
    relative, rendered, render_failures = render_component_catalog(root, registry, schema)
    if relative is None:
        failures.extend(render_failures)
        return
    if rendered is None:
        # Component source metadata diagnostics belong to the README sync checks,
        # which run in the same pass. Report the blocked catalog once instead of
        # repeating every source failure under a second label.
        source_failures = [failure for failure in render_failures if failure.startswith(LABEL)]
        failures.extend(
            source_failures or [f"{LABEL}: cannot generate {relative} until component source metadata is valid"]
        )
        return

    path = resolve(root, relative)
    if not path.is_file():
        failures.append(f"{LABEL}: registered path is missing: {relative}")
        return
    if read_text(path) != rendered:
        failures.append(
            f"{LABEL}: {relative} is stale; run python3 trackbed/scripts/generate-component-reference.py --write"
        )
