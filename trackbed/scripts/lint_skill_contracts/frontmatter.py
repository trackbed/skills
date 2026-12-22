from __future__ import annotations

import sys
from collections.abc import Mapping
from pathlib import Path

from .io import JsonObject
from .schema import ContractSchema, schema_agent_frontmatter_fields, schema_skill_frontmatter_fields

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from skill_frontmatter import frontmatter_block as frontmatter_block  # noqa: E402
from skill_frontmatter import frontmatter_boolean_value as frontmatter_boolean_value  # noqa: E402
from skill_frontmatter import frontmatter_values as frontmatter_values  # noqa: E402


def frontmatter_string_value(frontmatter: Mapping[str, object], field: str) -> str | None:
    value = frontmatter.get(field)
    return value if isinstance(value, str) else None


def frontmatter_type_errors(
    values: Mapping[str, object],
    schema: ContractSchema | None = None,
    *,
    component: str = "skill",
) -> list[tuple[str, str]]:
    """Validate the decoded values written to the frontmatter manifest."""
    errors: list[tuple[str, str]] = []
    fields: Mapping[str, object] = (
        schema_skill_frontmatter_fields(schema) if component == "skill" else schema_agent_frontmatter_fields(schema)
    )
    for field, contract in fields.items():
        if field not in values or not isinstance(contract, dict):
            continue
        expected_type = contract.get("type")
        value = values[field]
        if expected_type == "string" and not _is_non_empty_string(value):
            errors.append((field, "a non-empty string"))
        elif expected_type == "boolean" and frontmatter_boolean_value(values, field) is None:
            errors.append((field, "a boolean ('true' or 'false')"))
        elif expected_type == "text" and not isinstance(value, str):
            errors.append((field, "a string"))
        elif expected_type == "text_array" and not (
            isinstance(value, list) and all(isinstance(item, str) for item in value)
        ):
            errors.append((field, "an array of strings"))
        elif expected_type == "tool_list" and not (_is_non_empty_string(value) or _is_non_empty_string_array(value)):
            errors.append((field, "a non-empty string or array of non-empty strings"))
        elif expected_type == "string_array" and not _is_non_empty_string_array(value):
            errors.append((field, "a non-empty array of non-empty strings"))
    return errors


def read_frontmatter_source(path: Path) -> str:
    """Preserve the source's line endings for manifest-compatible decoding."""
    with path.open(encoding="utf-8", newline="") as source:
        return source.read()


def lint_frontmatter(text: str, location: str, failures: list[str], *, required: bool = True) -> JsonObject | None:
    """Decode source frontmatter and report parse failures in the lint output."""
    if frontmatter_block(text) is None:
        if required:
            failures.append(f"{location} is missing YAML frontmatter")
        return None
    try:
        return frontmatter_values(text)
    except ValueError as error:
        failures.append(f"{location}: {error}")
        return None


def _is_non_empty_string(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_non_empty_string_array(value: object) -> bool:
    return isinstance(value, list) and bool(value) and all(_is_non_empty_string(item) for item in value)


def expected_invocation(
    frontmatter: Mapping[str, object],
    schema: ContractSchema | None = None,
) -> str:
    """Return the README's Invocation value. User invocation is opt-in and model invocation is opt-out."""
    from .schema import skill_frontmatter_field_by_loader_property

    user_invocable_field = skill_frontmatter_field_by_loader_property(
        "userInvocable",
        "user-invocable",
        schema,
    )
    disable_model_invocation_field = skill_frontmatter_field_by_loader_property(
        "disableModelInvocation",
        "disable-model-invocation",
        schema,
    )
    user_invocable = frontmatter_boolean_value(frontmatter, user_invocable_field) is True
    model_invocation_enabled = frontmatter_boolean_value(frontmatter, disable_model_invocation_field) is not True
    if user_invocable and model_invocation_enabled:
        return "User, Auto"
    if user_invocable:
        return "User"
    if model_invocation_enabled:
        return "Background"
    return "Hidden"
