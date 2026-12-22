from __future__ import annotations

import json
from pathlib import Path
from typing import TypedDict, cast

from .io import JsonObject, rel, resolve
from .registry_types import Registry

DEFAULT_CONTRACT_SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schemas" / "skill-contracts.json"


class ContractSchema(TypedDict, total=False):
    """Top-level skill-contracts.json sections that the linter reads.

    Loading checks the outer object only. The readers below narrow each section.
    """

    skill_frontmatter: object
    agent_frontmatter: object
    source_manifest: object


def load_contract_schema_file(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_default_contract_schema_with_error() -> tuple[ContractSchema, str | None]:
    try:
        schema = load_contract_schema_file(DEFAULT_CONTRACT_SCHEMA_PATH)
    except OSError as exc:
        return {}, f"default contract schema: cannot read {DEFAULT_CONTRACT_SCHEMA_PATH}: {exc}"
    except json.JSONDecodeError as exc:
        return {}, f"default contract schema: {DEFAULT_CONTRACT_SCHEMA_PATH} is invalid JSON: {exc}"
    if not isinstance(schema, dict):
        return {}, f"default contract schema: {DEFAULT_CONTRACT_SCHEMA_PATH} must be a JSON object"
    return cast(ContractSchema, schema), None


DEFAULT_CONTRACT_SCHEMA, DEFAULT_CONTRACT_SCHEMA_ERROR = _load_default_contract_schema_with_error()


def contract_schema_path(root: Path, registry: Registry) -> Path:
    raw_path = registry.get("contract_schema")
    if isinstance(raw_path, str) and raw_path.strip():
        return resolve(root, raw_path)
    return DEFAULT_CONTRACT_SCHEMA_PATH


def load_contract_schema(
    root: Path,
    registry: Registry,
    failures: list[str],
) -> ContractSchema:
    """Load the registry's schema, reporting an unusable file and falling back to the packaged one."""
    path = contract_schema_path(root, registry)
    try:
        schema = load_contract_schema_file(path)
    except OSError as exc:
        failures.append(f"contract schema: cannot read {rel(path, root)}: {exc}")
        return _fallback_to_default_schema(path, failures)
    except json.JSONDecodeError as exc:
        failures.append(f"contract schema: {rel(path, root)} is invalid JSON: {exc}")
        return _fallback_to_default_schema(path, failures)
    if not isinstance(schema, dict):
        failures.append(f"contract schema: {rel(path, root)} must be a JSON object")
        return _fallback_to_default_schema(path, failures)
    return cast(ContractSchema, schema)


def _fallback_to_default_schema(path: Path, failures: list[str]) -> ContractSchema:
    if DEFAULT_CONTRACT_SCHEMA_ERROR is not None and path != DEFAULT_CONTRACT_SCHEMA_PATH:
        failures.append(DEFAULT_CONTRACT_SCHEMA_ERROR)
    return DEFAULT_CONTRACT_SCHEMA


def schema_skill_frontmatter_fields(
    schema: ContractSchema | None = None,
) -> JsonObject:
    contracts = schema or DEFAULT_CONTRACT_SCHEMA
    frontmatter = contracts.get("skill_frontmatter", {})
    fields = frontmatter.get("fields", {}) if isinstance(frontmatter, dict) else {}
    return fields if isinstance(fields, dict) else {}


def schema_agent_frontmatter_fields(schema: ContractSchema | None = None) -> dict[str, JsonObject]:
    """Return the agent field contracts unchecked: unlike the skill reader, a section that is no object raises."""
    contracts = schema or DEFAULT_CONTRACT_SCHEMA
    section = cast("dict[str, dict[str, JsonObject]]", contracts.get("agent_frontmatter", {}))
    return section.get("fields", {})


def skill_frontmatter_required_fields(schema: ContractSchema | None = None) -> list[str]:
    return [
        field
        for field, contract in schema_skill_frontmatter_fields(schema).items()
        if isinstance(contract, dict) and contract.get("required") is True
    ]


def skill_frontmatter_field_by_loader_property(
    loader_property: str,
    fallback: str,
    schema: ContractSchema | None = None,
) -> str:
    for field, contract in schema_skill_frontmatter_fields(schema).items():
        if isinstance(contract, dict) and contract.get("loader_property") == loader_property:
            return field
    return fallback


def schema_source_manifest(schema: ContractSchema | None = None) -> JsonObject:
    contracts = schema or DEFAULT_CONTRACT_SCHEMA
    manifest = contracts.get("source_manifest", {})
    return manifest if isinstance(manifest, dict) else {}


def source_manifest_required_fields(schema: ContractSchema | None = None) -> list[str]:
    fields = schema_source_manifest(schema).get("required_fields", [])
    return [str(field) for field in fields] if isinstance(fields, list) else []


def source_manifest_one_of_fields(schema: ContractSchema | None = None) -> list[str]:
    fields = schema_source_manifest(schema).get("one_of_fields", [])
    return [str(field) for field in fields] if isinstance(fields, list) else []
