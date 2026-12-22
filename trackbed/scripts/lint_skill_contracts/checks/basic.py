from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from ..frontmatter import lint_frontmatter, read_frontmatter_source
from ..io import JsonObject, read_text, rel, resolve, skill_paths
from ..registry_types import Registry
from ..strings import normalize_value
from .types import CheckResult, LintContext, TextContract, TextContractInventory


def iter_registry_entries(
    entries: object,
    key: str,
    failures: list[str],
) -> Iterator[tuple[str, JsonObject]]:
    """Yield each object entry with its name, or its position when it has none; report the malformed ones."""
    if not isinstance(entries, list):
        failures.append(f"{key}: registry entry must be a list")
        return
    items: list[object] = entries
    for index, entry in enumerate(items):
        if not isinstance(entry, dict):
            failures.append(f"{key}[{index}]: entry must be an object")
            continue
        record: JsonObject = entry
        label = f"{key}[{index}]"
        name = record.get("name")
        if not isinstance(name, str) or not name:
            failures.append(f"{label}: entry missing required string key 'name'")
        else:
            label = name
        yield label, record


def require_str_field(
    entry: JsonObject,
    key: str,
    label: str,
    failures: list[str],
) -> str | None:
    value = entry.get(key)
    if not isinstance(value, str) or not value:
        failures.append(f"{label}: entry missing required string key {key!r}")
        return None
    return value


def require_str_list_field(
    entry: JsonObject,
    key: str,
    label: str,
    failures: list[str],
) -> list[str] | None:
    """Return the valid strings and report the others, or None when the list is missing or empty."""
    value = entry.get(key)
    if not isinstance(value, list) or not value:
        failures.append(f"{label}: entry missing required list key {key!r}")
        return None
    paths: list[str] = []
    for item in value:
        if not isinstance(item, str):
            failures.append(f"{label}: {key!r} entries must be strings")
            continue
        if not item:
            failures.append(f"{label}: {key!r} entries must be non-empty strings")
            continue
        paths.append(item)
    return paths


def extract_contract_value(
    text: str,
    regex: str,
    normalizer: str | None,
) -> tuple[str, int] | None:
    source = text.replace("`", "")
    match = re.search(regex, source, flags=re.MULTILINE)
    if not match:
        return None
    value = match.group(1) if match.lastindex else match.group(0)
    line = source.count("\n", 0, match.start()) + 1
    return normalize_value(value, normalizer), line


@dataclass
class _TextContractCache:
    texts: dict[Path, str] = field(default_factory=dict)
    inventories: dict[tuple[Path, str], list[Path]] = field(default_factory=dict)

    def read(self, path: Path) -> str:
        key = path.resolve()
        if key not in self.texts:
            self.texts[key] = read_text(path)
        return self.texts[key]

    def discover(self, root: Path, pattern: str) -> list[Path]:
        key = (root, pattern)
        if key not in self.inventories:
            self.inventories[key] = skill_paths(root, pattern)
        return self.inventories[key]


def _normalize_text_contracts(registry: Registry, failures: list[str]) -> Iterator[TextContract]:
    # Yield one group at a time so its execution diagnostics precede the next
    # group's validation diagnostics, including partially valid path lists.
    for name, group in iter_registry_entries(registry.get("text_contracts", []), "text_contracts", failures):
        regex = require_str_field(group, "extract_regex", name, failures)
        paths = require_str_list_field(group, "paths", name, failures)
        if regex is None or paths is None:
            continue
        normalizer = group.get("normalizer")
        inventory = group.get("inventory")
        yield TextContract(
            label=name,
            extract_regex=regex,
            paths=tuple(paths),
            # Non-string JSON values historically use default whitespace normalization.
            normalizer=normalizer if isinstance(normalizer, str) else None,
            inventory=_normalize_text_contract_inventory(name, inventory, failures) if inventory is not None else None,
        )


def check_text_contracts(context: LintContext) -> CheckResult:
    """Fail when a registered copy differs from the first one after normalization."""
    result = CheckResult()
    root = context.root
    cache = _TextContractCache()
    for contract in _normalize_text_contracts(context.registry, result.failures):
        name = contract.label
        if contract.inventory is not None:
            inventory_result = _check_text_contract_inventory(context, name, contract.paths, contract.inventory, cache)
            result.failures.extend(inventory_result.failures)
        reference: tuple[str, str, int] | None = None
        for copy in contract.paths:
            path = resolve(root, copy)
            if not path.exists():
                result.failures.append(f"{name}: registered path is missing: {copy}")
                continue
            extracted = extract_contract_value(cache.read(path), contract.extract_regex, contract.normalizer)
            if extracted is None:
                result.failures.append(f"{name}: no registered contract match in {copy}")
                continue
            value, line = extracted
            if reference is None:
                reference = (value, copy, line)
                continue
            ref_value, ref_path, ref_line = reference
            if value != ref_value:
                result.failures.append(
                    f"{name}: {copy}:{line} differs from {ref_path}:{ref_line}; expected {ref_value!r}, got {value!r}"
                )
    return result


def _normalize_text_contract_inventory(
    name: str, inventory: object, failures: list[str]
) -> TextContractInventory | None:
    if not isinstance(inventory, dict):
        failures.append(f"{name}: inventory must be an object")
        return None

    fields: JsonObject = inventory
    pattern = fields.get("glob")
    marker = fields.get("marker")
    if not isinstance(pattern, str) or not pattern:
        failures.append(f"{name}: inventory glob must be a non-empty string")
        return None
    if not isinstance(marker, str) or not marker:
        failures.append(f"{name}: inventory marker must be a non-empty string")
        return None
    return TextContractInventory(glob=pattern, marker=marker)


def _check_text_contract_inventory(
    context: LintContext,
    name: str,
    registered_paths: tuple[str, ...],
    inventory: TextContractInventory,
    cache: _TextContractCache,
) -> CheckResult:
    result = CheckResult()
    registered = set(registered_paths)
    if len(registered) != len(registered_paths):
        result.failures.append(f"{name}: registered inventory contains duplicate paths")

    discovered: set[str] = set()
    for discovered_path in cache.discover(context.root, inventory.glob):
        marker_count = cache.read(discovered_path).count(inventory.marker)
        if marker_count == 0:
            continue
        relative = rel(discovered_path, context.root)
        discovered.add(relative)
        if marker_count != 1:
            result.failures.append(f"{name}: {relative} contains {marker_count} inventory markers; expected exactly 1")

    for path in sorted(discovered - registered):
        result.failures.append(f"{name}: discovered unregistered contract copy: {path}")
    for path in sorted(registered - discovered):
        result.failures.append(f"{name}: registered contract copy is not discoverable: {path}")
    if len(registered_paths) != len(discovered):
        result.failures.append(
            f"{name}: registered inventory count {len(registered_paths)} "
            f"does not equal discovered count {len(discovered)}"
        )

    return result


def heading_lines(text: str) -> list[tuple[int, str]]:
    matches = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if re.match(r"^#{1,6}\s+\S", stripped):
            matches.append((number, stripped))
    return matches


def check_ordered_heading_contracts(context: LintContext) -> CheckResult:
    """Require the registered headings in order. Other headings may appear between them."""
    result = CheckResult()
    root = context.root
    for name, group in iter_registry_entries(
        context.registry.get("ordered_heading_contracts", []), "ordered_heading_contracts", result.failures
    ):
        expected = require_str_list_field(group, "headings", name, result.failures)
        paths = require_str_list_field(group, "paths", name, result.failures)
        if expected is None or paths is None:
            continue
        for copy in paths:
            path = resolve(root, copy)
            if not path.exists():
                result.failures.append(f"{name}: registered path is missing: {copy}")
                continue
            headings = heading_lines(read_text(path))
            last_index = -1
            for heading in expected:
                found = next(
                    (
                        (index, line_no)
                        for index, (line_no, actual) in enumerate(headings)
                        if index > last_index and actual == heading
                    ),
                    None,
                )
                if found is None:
                    result.failures.append(f"{name}: missing or out-of-order heading {heading!r} in {copy}")
                    break
                last_index = found[0]
    return result


def check_required_file_contracts(context: LintContext) -> CheckResult:
    """Require each registered file to exist with the listed frontmatter values and text."""
    result = CheckResult()
    root = context.root
    for name, contract in iter_registry_entries(
        context.registry.get("required_file_contracts", []), "required_file_contracts", result.failures
    ):
        copy = require_str_field(contract, "path", name, result.failures)
        if copy is None:
            continue
        path = resolve(root, copy)
        if not path.exists():
            result.failures.append(f"{name}: registered path is missing: {copy}")
            continue

        text = read_text(path)
        frontmatter_contract = contract.get("frontmatter", {})
        if frontmatter_contract:
            if not isinstance(frontmatter_contract, dict):
                result.failures.append(f"{name}: 'frontmatter' contract must be an object")
            else:
                frontmatter = lint_frontmatter(read_frontmatter_source(path), f"{name}: {copy}", result.failures)
                if frontmatter is not None:
                    for field, expected in frontmatter_contract.items():
                        if field not in frontmatter:
                            result.failures.append(f"{name}: {copy} is missing frontmatter field {field!r}")
                            continue
                        actual = frontmatter[field]
                        if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
                            result.failures.append(
                                f"{name}: {copy} frontmatter field {field!r} expected {expected!r}, got {actual!r}"
                            )

        contains = contract.get("contains", [])
        if not isinstance(contains, list):
            result.failures.append(f"{name}: 'contains' contract must be a list")
            contains = []
        for required_text in contains:
            if not isinstance(required_text, str):
                result.failures.append(f"{name}: 'contains' entries must be strings")
                continue
            if required_text not in text:
                result.failures.append(f"{name}: {copy} is missing required text {required_text!r}")
    return result
