from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..frontmatter import (
    frontmatter_string_value,
    frontmatter_type_errors,
    lint_frontmatter,
    read_frontmatter_source,
)
from ..io import read_text, rel, skill_paths
from ..schema import DEFAULT_CONTRACT_SCHEMA, skill_frontmatter_required_fields
from .suite_references import check_suite_references
from .types import CheckResult, LintContext


def mechanical_config(context: LintContext, result: CheckResult) -> dict[str, Any] | None:
    config = context.registry.get("mechanical", {})
    if not isinstance(config, dict):
        result.failures.append("mechanical: registry entry must be an object")
        return None
    for field in (
        "max_skill_lines",
        "warn_skill_lines",
        "skill_line_report_limit",
        "max_description_chars",
        "warn_description_chars",
        "skill_description_report_limit",
    ):
        if field in config and (type(config[field]) is not int or config[field] < 0):
            result.failures.append(f"mechanical: {field} must be a non-negative integer")
    for field in ("required_frontmatter", "allow_line_count_over"):
        if field in config and (
            not isinstance(config[field], list) or not all(isinstance(item, str) and item for item in config[field])
        ):
            result.failures.append(f"mechanical: {field} must be an array of non-empty strings")
    for field in ("skill_glob", "agent_glob"):
        if field in config and (not isinstance(config[field], str) or not config[field]):
            result.failures.append(f"mechanical: {field} must be a non-empty string")
    return None if result.failures else config


@dataclass(frozen=True)
class SkillFileLimits:
    required_fields: tuple[str, ...]
    line_allowlist: frozenset[str]
    max_lines: int
    max_description: int


def skill_file_limits(context: LintContext, config: dict[str, Any], result: CheckResult) -> SkillFileLimits:
    if "contract_schema" in context.registry and "required_frontmatter" in config:
        result.failures.append(
            "mechanical: required_frontmatter must come from contract_schema, not synced-contracts.yaml"
        )
    required_fields = config.get("required_frontmatter")
    if required_fields is None:
        required_fields = skill_frontmatter_required_fields(context.schema)
    return SkillFileLimits(
        required_fields=tuple(required_fields),
        line_allowlist=frozenset(config.get("allow_line_count_over", [])),
        max_lines=config.get("max_skill_lines", 500),
        max_description=config.get("max_description_chars", 1024),
    )


def check_skill_file(
    context: LintContext, path: Path, limits: SkillFileLimits, result: CheckResult
) -> tuple[int, int | None]:
    """Check one SKILL.md and return its line count and description length."""
    relative = rel(path, context.root)
    text = read_frontmatter_source(path)
    line_count = len(text.splitlines())
    if line_count > limits.max_lines and relative not in limits.line_allowlist:
        result.failures.append(
            f"mechanical: {relative} has {line_count} lines, exceeds {limits.max_lines}; "
            "move reference material out of SKILL.md or add a registry burndown entry"
        )

    frontmatter = lint_frontmatter(text, f"mechanical: {relative}", result.failures)
    if frontmatter is None:
        return line_count, None
    for field in limits.required_fields:
        if field not in frontmatter:
            result.failures.append(f"mechanical: {relative} is missing frontmatter field {field!r}")
    for field, expected_type in frontmatter_type_errors(frontmatter, context.schema):
        result.failures.append(f"mechanical: {relative} frontmatter field {field!r} must be {expected_type}")
    description = frontmatter_string_value(frontmatter, "description")
    if description is None:
        return line_count, None
    if len(description) > limits.max_description:
        result.failures.append(
            f"mechanical: {relative} description is {len(description)} chars, exceeds {limits.max_description}"
        )
    return line_count, len(description)


def check_single_skill(context: LintContext, path: Path) -> CheckResult:
    """Run only the per-file SKILL.md checks, fast enough for an edit loop."""
    result = CheckResult()
    config = mechanical_config(context, result)
    if config is None:
        return result
    check_skill_file(context, path, skill_file_limits(context, config, result), result)
    return result


def check_mechanical(context: LintContext) -> CheckResult:
    result = CheckResult()
    config = mechanical_config(context, result)
    if config is None:
        return result
    pattern = config.get("skill_glob", "trackbed/skills/*/SKILL.md")
    warn_lines = config.get("warn_skill_lines", 0)
    report_limit = config.get("skill_line_report_limit", 20)
    warn_description = config.get("warn_description_chars", 0)
    description_report_limit = config.get("skill_description_report_limit", 20)
    limits = skill_file_limits(context, config, result)
    max_lines = limits.max_lines
    max_description = limits.max_description
    long_skill_entries: list[tuple[int, str]] = []
    long_description_entries: list[tuple[int, str]] = []

    for path in skill_paths(context.root, pattern):
        relative = rel(path, context.root)
        line_count, description_length = check_skill_file(context, path, limits, result)
        if warn_lines > 0 and line_count >= warn_lines:
            long_skill_entries.append((line_count, relative))
        if description_length is not None and warn_description > 0 and description_length >= warn_description:
            long_description_entries.append((description_length, relative))

    agent_result = check_agent_frontmatter(context)
    result.failures.extend(agent_result.failures)

    size_result = check_file_line_budgets(context)
    result.failures.extend(size_result.failures)
    result.warnings.extend(size_result.warnings)

    instruction_result = check_instruction_char_budget(context)
    result.failures.extend(instruction_result.failures)
    result.warnings.extend(instruction_result.warnings)
    result.overflow.extend(instruction_result.overflow)

    require_skill_contract_coverage = config.get("require_skill_contract_coverage", False)
    if not isinstance(require_skill_contract_coverage, bool):
        result.failures.append("mechanical: require_skill_contract_coverage must be a boolean")
        require_skill_contract_coverage = False
    coverage_result = check_skill_contract_coverage(
        context,
        required=require_skill_contract_coverage,
    )
    result.failures.extend(coverage_result.failures)
    result.warnings.extend(coverage_result.warnings)

    if warn_lines > 0:
        sorted_long_skills = sorted(long_skill_entries, key=lambda item: (-item[0], item[1]))
        for index, (line_count, relative) in enumerate(sorted_long_skills):
            if line_count > max_lines:
                status = "over hard budget"
            elif line_count == max_lines:
                status = "at hard budget"
            else:
                status = f"{max_lines - line_count} lines below hard budget"
            result.add_ranked_warning(
                index,
                report_limit,
                f"mechanical: long-skill burndown: {relative} has {line_count} lines "
                f"({status}; warn at {warn_lines}, fail above {max_lines})",
            )

    if warn_description > 0:
        sorted_long_descriptions = sorted(long_description_entries, key=lambda item: (-item[0], item[1]))
        for index, (description_length, relative) in enumerate(sorted_long_descriptions):
            if description_length > max_description:
                status = "over hard budget"
            elif description_length == max_description:
                status = "at hard budget"
            else:
                status = f"{max_description - description_length} chars below hard budget"
            result.add_ranked_warning(
                index,
                description_report_limit,
                f"mechanical: long-description burndown: {relative} description is {description_length} chars "
                f"({status}; warn at {warn_description}, fail above {max_description})",
            )
    return result


def check_skill_contract_coverage(context: LintContext, *, required: bool = False) -> CheckResult:
    result = CheckResult()
    config = context.registry.get("skill_contract_coverage")
    if config is None:
        if required:
            result.failures.append("mechanical: skill_contract_coverage is required")
        return result
    if not isinstance(config, dict):
        result.failures.append("mechanical: skill_contract_coverage must be an object")
        return result

    inventory_relative = config.get("inventory")
    mechanical_only = config.get("mechanical_only")
    if not isinstance(inventory_relative, str) or not inventory_relative:
        result.failures.append(
            "mechanical: skill_contract_coverage.inventory must be a non-empty repository-relative path"
        )
        return result
    if not isinstance(mechanical_only, list) or not all(isinstance(path, str) and path for path in mechanical_only):
        result.failures.append("mechanical: skill_contract_coverage.mechanical_only must be an array of skill paths")
        return result

    inventory_path = (context.root / inventory_relative).resolve()
    try:
        inventory_path.relative_to(context.root)
    except ValueError:
        result.failures.append(f"mechanical: skill contract inventory escapes repository root: {inventory_relative}")
        return result

    try:
        inventory = json.loads(read_text(inventory_path))
    except (OSError, json.JSONDecodeError) as error:
        result.failures.append(f"mechanical: cannot load skill contract inventory {inventory_relative}: {error}")
        return result
    if not isinstance(inventory, dict):
        result.failures.append(f"mechanical: skill contract inventory {inventory_relative} must be a JSON object")
        return result

    if "skill_contracts" in inventory:
        result.failures.append(
            f"mechanical: {inventory_relative}.skill_contracts is no longer read; suite coverage is derived "
            "from suite file reads, so record only skill_contract_exceptions"
        )

    validated_config = mechanical_config(context, result)
    if validated_config is None:
        return result
    pattern = validated_config.get("skill_glob", "trackbed/skills/*/SKILL.md")
    discovered = {rel(path, context.root) for path in skill_paths(context.root, pattern)}
    reference_result, coverage = check_suite_references(context.root, inventory, discovered)
    result.failures.extend(reference_result.failures)
    mapped = {skill for skills in coverage.values() for skill in skills}

    baseline = set(mechanical_only)
    if len(baseline) != len(mechanical_only):
        result.failures.append("mechanical: skill_contract_coverage.mechanical_only contains duplicate paths")
    for skill in sorted(mapped & baseline):
        result.failures.append(f"mechanical: covered skill is still listed as mechanical-only: {skill}")
    for skill in sorted(baseline - discovered):
        result.failures.append(f"mechanical: mechanical-only skill is not discovered: {skill}; remove or fix the entry")
    for skill in sorted(discovered - mapped - baseline):
        result.failures.append(
            f"mechanical: skill contract coverage is unclassified: {skill}; "
            "add a suite that reads the skill or an explicit mechanical-only burndown entry"
        )
    for skill in sorted(baseline & discovered):
        result.warnings.append(
            f"mechanical: skill-contract burndown: {skill} has mechanical checks only; add a suite that reads the skill"
        )

    return result


def check_file_line_budgets(context: LintContext) -> CheckResult:
    result = CheckResult()
    config = mechanical_config(context, result)
    if config is None:
        return result
    budgets = config.get("file_line_budgets", [])
    if not isinstance(budgets, list):
        result.failures.append("mechanical: file_line_budgets must be an array")
        return result

    for budget in budgets:
        if not isinstance(budget, dict):
            result.failures.append("mechanical: each file_line_budgets entry must be an object")
            continue
        name = budget.get("name")
        patterns = budget.get("globs")
        warn_lines = budget.get("warn_lines")
        baseline = budget.get("baseline", {})
        excluded = budget.get("excluded", [])
        if (
            not isinstance(name, str)
            or not name
            or not isinstance(patterns, list)
            or not patterns
            or not all(isinstance(pattern, str) and pattern for pattern in patterns)
            or not isinstance(warn_lines, int)
            or isinstance(warn_lines, bool)
            or warn_lines <= 0
            or not isinstance(baseline, dict)
            or not all(
                isinstance(path, str) and path and isinstance(lines, int) and not isinstance(lines, bool) and lines > 0
                for path, lines in baseline.items()
            )
            or not isinstance(excluded, list)
            or not all(isinstance(path, str) and path for path in excluded)
        ):
            result.failures.append(
                "mechanical: file line budget entries require a name, non-empty globs, "
                "a positive warn_lines integer, a path-to-line-count baseline, and path exclusions"
            )
            continue

        excluded_paths = set(excluded)
        discovered = {
            rel(path, context.root): path
            for pattern in patterns
            for path in skill_paths(context.root, pattern)
            if rel(path, context.root) not in excluded_paths
        }
        for relative, path in sorted(discovered.items()):
            line_count = len(read_text(path).splitlines())
            baseline_lines = baseline.get(relative)
            if line_count < warn_lines and baseline_lines is None:
                continue
            if baseline_lines is None:
                result.warnings.append(
                    f"mechanical: {name} size budget: unbaselined {relative} has "
                    f"{line_count} lines (warn at {warn_lines}); shrink it or record the reviewed baseline"
                )
                continue
            if line_count < warn_lines:
                result.warnings.append(
                    f"mechanical: {name} size baseline can be removed: {relative} has "
                    f"{line_count} lines (warn at {warn_lines})"
                )
                continue
            delta = line_count - baseline_lines
            if delta > 0:
                line_noun = "line" if delta == 1 else "lines"
                comparison = f"{delta} {line_noun} above baseline {baseline_lines}"
            elif delta < 0:
                improvement = -delta
                line_noun = "line" if improvement == 1 else "lines"
                comparison = f"{improvement} {line_noun} below baseline {baseline_lines}; lower the baseline"
            else:
                comparison = f"at baseline {baseline_lines}"
            result.warnings.append(
                f"mechanical: {name} size baseline: {relative} has {line_count} lines "
                f"({comparison}; warn at {warn_lines})"
            )

        for relative in sorted(set(baseline) - set(discovered)):
            result.warnings.append(
                f"mechanical: {name} size baseline is not discovered: {relative}; remove or fix the entry"
            )

    return result


def check_instruction_char_budget(context: LintContext) -> CheckResult:
    """Warn about instruction files an agent cannot read in one shell call.

    Line budgets miss these files because a paragraph is one line however long it is.
    """
    result = CheckResult()
    config = mechanical_config(context, result)
    if config is None or "instruction_char_budget" not in config:
        return result
    budget = config["instruction_char_budget"]
    if not isinstance(budget, dict):
        result.failures.append("mechanical: instruction_char_budget must be an object")
        return result
    patterns = budget.get("globs")
    warn_chars = budget.get("warn_chars")
    report_limit = budget.get("report_limit", 20)
    if (
        not isinstance(patterns, list)
        or not patterns
        or not all(isinstance(pattern, str) and pattern for pattern in patterns)
        or type(warn_chars) is not int
        or warn_chars <= 0
        or type(report_limit) is not int
        or report_limit < 0
    ):
        result.failures.append(
            "mechanical: instruction_char_budget requires non-empty globs, a positive warn_chars integer, "
            "and a non-negative report_limit integer"
        )
        return result

    sizes = {
        rel(path, context.root): len(read_text(path))
        for pattern in patterns
        for path in skill_paths(context.root, pattern)
    }
    over = sorted(((chars, path) for path, chars in sizes.items() if chars > warn_chars), key=lambda x: (-x[0], x[1]))
    for index, (chars, relative) in enumerate(over):
        result.add_ranked_warning(
            index,
            report_limit,
            f"mechanical: long-instructions burndown: {relative} has {chars} chars "
            f"({chars - warn_chars} over; warn above {warn_chars}); split it by phase and load each part when needed",
        )
    return result


def check_agent_frontmatter(context: LintContext) -> CheckResult:
    result = CheckResult()
    config = mechanical_config(context, result)
    if config is None:
        return result
    pattern = config.get("agent_glob", "trackbed/agents/*.md")
    max_description = config.get("max_description_chars", 1024)

    for path in skill_paths(context.root, pattern):
        relative = rel(path, context.root)
        text = read_frontmatter_source(path)
        frontmatter = lint_frontmatter(text, f"mechanical: {relative}", result.failures)
        if frontmatter is None:
            continue

        for field, expected_type in frontmatter_type_errors(frontmatter, context.schema, component="agent"):
            result.failures.append(f"mechanical: {relative} frontmatter field {field!r} must be {expected_type}")

        fields = (context.schema or DEFAULT_CONTRACT_SCHEMA).get("agent_frontmatter", {}).get("fields", {})
        for field, contract in fields.items():
            if contract.get("required") and field not in frontmatter and field != "description":
                result.failures.append(f"mechanical: {relative} is missing frontmatter field {field!r}")
        expected_name = path.stem
        actual_name = frontmatter_string_value(frontmatter, "name")
        if actual_name is not None and actual_name != expected_name:
            result.failures.append(
                f"mechanical: {relative} frontmatter name {actual_name!r} "
                f"does not match agent filename {expected_name!r}"
            )
        description = frontmatter_string_value(frontmatter, "description")
        if "description" not in frontmatter or description is not None and not description.strip():
            result.failures.append(f"mechanical: {relative} is missing frontmatter field 'description'")
        elif description is not None and len(description) > max_description:
            result.failures.append(
                f"mechanical: {relative} description is {len(description)} chars, exceeds {max_description}"
            )
    return result
