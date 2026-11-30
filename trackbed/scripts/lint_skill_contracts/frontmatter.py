from __future__ import annotations

import math
import re
from typing import Any

from .schema import schema_skill_frontmatter_fields
from .strings import is_empty_value, strip_quotes

_YAML_BOOLEAN_VALUES = {"true", "false"}
_YAML_NULL_VALUES = {"", "null", "~"}
_YAML_NUMBER_PATTERN = re.compile(r"^-?[0-9]+(?:\.[0-9]+)?$")
_YAML_FLOW_NUMBER_PATTERN = re.compile(
    r"^[+-]?(?:[0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?"
    r"|\.[0-9]+(?:[eE][+-]?[0-9]+)?|0o[0-7]+|0x[0-9a-fA-F]+"
    r"|\.(?:inf|Inf|INF|nan|NaN|NAN))$"
)
_YAML_BLOCK_SCALAR_PATTERN = re.compile(r"^[|>](?:[+-][1-9]?|[1-9][+-]?)?(?:\s+#.*)?$")
_YAML_DOUBLE_QUOTE_ESCAPES = {
    "0": "\0",
    "a": "\a",
    "b": "\b",
    "t": "\t",
    "n": "\n",
    "v": "\v",
    "f": "\f",
    "r": "\r",
    "e": "\x1b",
    " ": " ",
    '"': '"',
    "/": "/",
    "\\": "\\",
    "N": "\u0085",
    "_": "\u00a0",
    "L": "\u2028",
    "P": "\u2029",
}
_YAML_HEX_ESCAPE_LENGTHS = {"x": 2, "u": 4, "U": 8}


class _BlockScalar(str):
    pass


def parse_frontmatter(text: str) -> dict[str, str] | None:
    lines = text.splitlines()
    if not lines or lines[0] != "---":
        return None
    end = None
    for index, line in enumerate(lines[1:], start=1):
        if line == "---":
            end = index
            break
    if end is None:
        return None

    frontmatter: dict[str, str] = {}
    for line in lines[1:end]:
        match = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if match:
            frontmatter[match.group(1)] = strip_quotes(match.group(2))
    return frontmatter


def parse_frontmatter_bool(frontmatter: dict[str, str], field: str) -> bool:
    return strip_quotes(frontmatter.get(field, "")).lower() == "true"


def frontmatter_boolean_value(text: str, field: str) -> bool | None:
    """Decode a source scalar with the same rules as boolean type validation."""
    return _decode_yaml_boolean(_raw_frontmatter_values(text).get(field, ""))


def frontmatter_string_value(text: str, field: str) -> str | None:
    """Return a scalar field's decoded value, including multiline YAML forms."""
    value = _raw_frontmatter_values(text).get(field)
    if not isinstance(value, str):
        return None
    if isinstance(value, _BlockScalar):
        return str(value)
    decoded = _decode_yaml_quoted_string(value.strip())
    return decoded if decoded is not None else value


def frontmatter_type_errors(
    text: str,
    schema: dict[str, Any] | None = None,
    *,
    component: str = "skill",
) -> list[tuple[str, str]]:
    """Return schema type errors without changing the linter's string parser."""
    values = _raw_frontmatter_values(text)
    errors: list[tuple[str, str]] = []
    from .schema import DEFAULT_CONTRACT_SCHEMA

    fields = (
        schema_skill_frontmatter_fields(schema)
        if component == "skill"
        else (schema or DEFAULT_CONTRACT_SCHEMA).get("agent_frontmatter", {}).get("fields", {})
    )
    for field, contract in fields.items():
        if field not in values or not isinstance(contract, dict):
            continue
        expected_type = contract.get("type")
        value = values[field]
        if (
            component == "agent"
            and expected_type in {"string", "text"}
            and (
                not isinstance(value, str)
                or (
                    not isinstance(value, _BlockScalar)
                    and field not in {"name", "description", "model"}
                    and value.strip().startswith(("[", "{"))
                )
            )
        ):
            errors.append((field, "a string" if expected_type == "text" else "a non-empty string"))
        elif expected_type == "string" and not _is_non_empty_yaml_string(value):
            errors.append((field, "a non-empty string"))
        elif expected_type == "boolean" and not _is_yaml_boolean(value):
            errors.append((field, "a boolean ('true' or 'false')"))
        elif expected_type == "text" and (
            not isinstance(value, str)
            or not (
                isinstance(value, _BlockScalar)
                or _is_non_empty_yaml_string(value)
                or _decode_yaml_quoted_string(value.strip()) is not None
            )
        ):
            errors.append((field, "a string"))
        elif expected_type == "text_array" and not _is_text_array(value):
            errors.append((field, "an array of strings"))
        elif expected_type == "tool_list" and not (
            _is_non_empty_yaml_string(value)
            and (isinstance(value, _BlockScalar) or not str(value).strip().startswith(("[", "{")))
            or _is_non_empty_string_array(value)
        ):
            errors.append((field, "a non-empty string or array of non-empty strings"))
        elif expected_type == "string_array" and not _is_non_empty_string_array(value):
            errors.append((field, "a non-empty array of non-empty strings"))
    return errors


def frontmatter_block(text: str) -> str | None:
    """Return the text between the frontmatter delimiters this parser reads."""
    lines = text.replace("\r\n", "\n").split("\n")
    delimiter = re.compile(r"[\s\ufeff]*---[\s\ufeff]*")
    if not delimiter.fullmatch(lines[0]):
        return None
    for end, line in enumerate(lines[1:], 1):
        if delimiter.fullmatch(line):
            return "\n".join(lines[1:end])
    return None


def frontmatter_values(text: str) -> dict[str, Any]:
    """Decode every top-level field into the JSON value YAML gives it.

    Plain scalars follow the Codex converter's legacy rules: only `true`,
    `false`, `null`, `~`, and plain decimal numbers keep their YAML type, and the
    `_LEGACY_STRING_FLOW_KEYS` fields keep flow-looking values as text. A
    nested block mapping, which the raw parser does not read, decodes as `{}`
    inside a sequence and as `None` for a field; so do YAML infinities and NaN,
    which JSON cannot hold, inside a flow collection.
    """
    values = _raw_frontmatter_values(text, converter_compatible=True)
    return {field: _decoded_value(field, value) for field, value in values.items()}


_LEGACY_STRING_FLOW_KEYS = frozenset(
    {"argument-hint", "description", "disable-model-invocation", "model", "name", "summary", "user-invocable"}
)
_FLOW_BOOLEAN_VALUES = {"true": True, "True": True, "TRUE": True, "false": False, "False": False, "FALSE": False}
_FLOW_NULL_VALUES = {"", "~", "null", "Null", "NULL"}


class _InvalidFlowCollection(ValueError):
    pass


def _decoded_value(field: str, value: str | list[str]) -> Any:
    if isinstance(value, _BlockScalar):
        return str(value)
    if isinstance(value, list):
        return [_decoded_sequence_item(item) for item in value]
    return _decoded_plain_or_quoted(value, legacy_string_flow=field in _LEGACY_STRING_FLOW_KEYS)


def _decoded_sequence_item(item: str) -> Any:
    if isinstance(item, _BlockScalar):
        return str(item)
    if item == "{":
        return {}
    return _decoded_plain_or_quoted(item, legacy_string_flow=False)


def _decoded_plain_or_quoted(value: str, *, legacy_string_flow: bool) -> Any:
    normalized = value.strip()
    if normalized.startswith(('"', "'")):
        decoded = _decode_yaml_quoted_string(_folded_quoted_scalar(normalized))
        if decoded is None:
            raise ValueError("Invalid frontmatter YAML: invalid quoted scalar")
        return decoded
    if normalized.startswith(("[", "{")) and not legacy_string_flow:
        try:
            return _decoded_flow_collection(normalized)
        except _InvalidFlowCollection:
            return normalized
    if normalized in _YAML_BOOLEAN_VALUES:
        return normalized == "true"
    if normalized in _YAML_NULL_VALUES:
        return None
    if _YAML_NUMBER_PATTERN.fullmatch(normalized):
        return _flow_number(normalized)
    return " ".join(normalized.split("\n"))


def _folded_quoted_scalar(value: str) -> str:
    """Fold the line breaks of a multi-line quoted scalar as YAML does."""
    lines = value.split("\n")
    folded = lines[0]
    pending_breaks = 0
    for line in lines[1:]:
        if not line:
            pending_breaks += 1
            continue
        if pending_breaks:
            folded += "\n" * pending_breaks + line
        elif value[0] == '"' and (len(folded) - len(folded.rstrip("\\"))) % 2 == 1:
            folded += "\n" + line
        else:
            folded += " " + line
        pending_breaks = 0
    return folded + "\n" * pending_breaks


def _decoded_flow_collection(value: str) -> Any:
    opener, closer = value[0], "]" if value[0] == "[" else "}"
    if not value.endswith(closer):
        raise _InvalidFlowCollection(value)
    items = _split_flow_items(value[1:-1])
    if opener == "[":
        return [_decoded_flow_item(item) for item in items]
    mapping: dict[str, Any] = {}
    for item in items:
        key, _, entry = _split_flow_pair(item)
        mapping[str(_decoded_flow_item(key))] = _decoded_flow_item(entry)
    return mapping


def _split_flow_items(inner: str) -> list[str]:
    items: list[str] = []
    current: list[str] = []
    depth = 0
    quote: str | None = None
    index = 0
    while index < len(inner):
        character = inner[index]
        if quote == '"' and character == "\\" and index + 1 < len(inner):
            current.extend((character, inner[index + 1]))
            index += 2
            continue
        if quote is not None:
            if character == quote and quote == "'" and inner[index + 1 : index + 2] == "'":
                current.extend((character, character))
                index += 2
                continue
            if character == quote:
                quote = None
        elif character in {'"', "'"} and _opens_flow_quote("".join(current)):
            quote = character
        elif character in "[{":
            depth += 1
        elif character in "]}":
            depth -= 1
            if depth < 0:
                raise _InvalidFlowCollection(inner)
        elif character == "," and depth == 0:
            items.append("".join(current).strip())
            current = []
            index += 1
            continue
        current.append(character)
        index += 1
    if quote is not None or depth != 0:
        raise _InvalidFlowCollection(inner)
    final_item = "".join(current).strip()
    if final_item:
        items.append(final_item)
    if any(not item for item in items):
        raise _InvalidFlowCollection(inner)
    return items


def _opens_flow_quote(prefix: str) -> bool:
    stripped = prefix.strip()
    return not stripped or stripped.endswith(":")


def _split_flow_pair(item: str) -> tuple[str, str, str]:
    if item.startswith(('"', "'")):
        end = _quoted_scalar_end(item)
        if end is not None:
            remainder = item[end + 1 :].lstrip()
            if remainder.startswith(":"):
                return item[: end + 1], ":", remainder[1:].strip()
    match = re.match(r"^(.*?):(?:\s+(.*))?$", item, re.DOTALL)
    if match is None or item.startswith(("[", "{")):
        return item, "", ""
    return match.group(1).strip(), ":", (match.group(2) or "").strip()


def _decoded_flow_item(item: str) -> Any:
    normalized = item.strip()
    if normalized.startswith("*"):
        raise _InvalidFlowCollection(normalized)
    anchor = re.match(r"^&[^\s,\[\]{}]+(?:\s+(.*))?$", normalized, re.DOTALL)
    if anchor:
        return _decoded_flow_item(anchor.group(1) or "")
    tag = re.match(r"^!!str(?:\s+(.*))?$", normalized, re.DOTALL)
    if tag:
        tagged = (tag.group(1) or "").strip()
        decoded = _decode_yaml_quoted_string(tagged)
        return tagged if decoded is None else decoded
    if normalized.startswith(('"', "'")):
        decoded = _decode_yaml_quoted_string(normalized)
        if decoded is None:
            raise _InvalidFlowCollection(normalized)
        return decoded
    if normalized.startswith(("[", "{")):
        return _decoded_flow_collection(normalized)
    key, separator, entry = _split_flow_pair(normalized)
    if separator:
        return {str(_decoded_flow_item(key)): _decoded_flow_item(entry)}
    if normalized in _FLOW_BOOLEAN_VALUES:
        return _FLOW_BOOLEAN_VALUES[normalized]
    if normalized in _FLOW_NULL_VALUES:
        return None
    if _YAML_FLOW_NUMBER_PATTERN.fullmatch(normalized):
        return _flow_number(normalized)
    return normalized


def _flow_number(value: str) -> int | float | None:
    unsigned = value.lstrip("+-")
    if unsigned.startswith("0x"):
        return int(unsigned, 16)
    if unsigned.startswith("0o"):
        return int(unsigned[2:], 8)
    if unsigned.lower() in {".inf", ".nan"}:
        return None
    if re.fullmatch(r"[+-]?[0-9]+", value):
        return int(value)
    number = float(value)
    return number if math.isfinite(number) else None


def _block_scalar(lines: list[str], header: str, parent_indent: int) -> str:
    indicator = re.search(r"[1-9]", header.split("#", 1)[0])
    indent = (
        parent_indent + int(indicator.group())
        if indicator
        else next((_leading_whitespace(line) for line in lines if line.strip()), parent_indent + 1)
    )
    content = [line[indent:] if line.strip() else "" for line in lines]
    if header.startswith("|"):
        return _BlockScalar("\n".join(content).rstrip())
    decoded: list[str] = []
    for index, line in enumerate(content):
        decoded.append(line)
        if index + 1 == len(content):
            break
        following = content[index + 1]
        if line and following and not line[0].isspace() and not following[0].isspace():
            decoded.append(" ")
        elif line and not line[0].isspace() and not following:
            next_text = next((candidate for candidate in content[index + 2 :] if candidate), "")
            if next_text and next_text[0].isspace():
                decoded.append("\n")
        else:
            decoded.append("\n")
    return _BlockScalar("".join(decoded).rstrip())


def _raw_frontmatter_values(text: str, *, converter_compatible: bool = False) -> dict[str, str | list[str]]:
    if converter_compatible:
        block = frontmatter_block(text)
        if block is None:
            return {}
        lines = block.split("\n")
        root_indent = next(
            (_leading_whitespace(line) for line in lines if line.strip() and not line.lstrip().startswith("#")),
            0,
        )
        if root_indent:
            lines = [line[min(root_indent, _leading_whitespace(line)) :] for line in lines]
        index, end = 0, len(lines)
    else:
        lines = text.splitlines()
        if not lines or lines[0] != "---":
            return {}
        try:
            end = lines.index("---", 1)
        except ValueError:
            return {}
        index = 1

    values: dict[str, str | list[str]] = {}
    while index < end:
        line = lines[index]
        match = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if match:
            field, raw_value = match.groups()
        elif converter_compatible and line.startswith(('"', "'")):
            key_end = _quoted_scalar_end(line)
            if key_end is None:
                index += 1
                continue
            field = _decode_yaml_quoted_string(line[: key_end + 1])
            prefix, separator, raw_value = line[key_end + 1 :].partition(":")
            if field is None or prefix.strip() or not separator:
                index += 1
                continue
            raw_value = raw_value.lstrip()
        else:
            index += 1
            continue
        if converter_compatible and field in values:
            raise ValueError(f"Invalid frontmatter YAML: duplicate key {field!r}")
        if _YAML_BLOCK_SCALAR_PATTERN.fullmatch(raw_value.strip()):
            scalar_lines: list[str] = []
            scalar_index = index + 1
            while scalar_index < end:
                line = lines[scalar_index]
                if line and not line[0].isspace():
                    break
                scalar_lines.append(line)
                scalar_index += 1
            values[field] = _block_scalar(scalar_lines, raw_value.strip(), 0)
            index = scalar_index
            continue
        if raw_value.startswith(('"', "'")) and not _quoted_scalar_is_closed(raw_value):
            quoted_lines = [raw_value]
            quoted_index = index + 1
            while quoted_index < end:
                quoted_lines.append(lines[quoted_index].strip())
                if _quoted_scalar_is_closed("\n".join(quoted_lines)):
                    quoted_index += 1
                    break
                quoted_index += 1
            values[field] = _strip_quoted_scalar_comment("\n".join(quoted_lines))
            index = quoted_index
            continue
        if raw_value:
            values[field] = (
                _strip_quoted_scalar_comment(raw_value) if raw_value.startswith(('"', "'")) else raw_value.strip()
            )
            index += 1
            continue

        items: list[str] = []
        item_index = index + 1
        while item_index < end:
            item_line = lines[item_index]
            if not item_line.strip() or item_line.lstrip().startswith("#"):
                item_index += 1
                continue
            item_pattern = r"^\s*-\s+(.*)$" if converter_compatible else r"^\s+-\s*(.*)$"
            item_match = re.match(item_pattern, item_line)
            if not item_match:
                break
            item = item_match.group(1).strip()
            item_indent = len(item_line) - len(item_line.lstrip())
            if _YAML_BLOCK_SCALAR_PATTERN.fullmatch(item):
                scalar_lines: list[str] = []
                scalar_index = item_index + 1
                while scalar_index < end:
                    scalar_line = lines[scalar_index]
                    if scalar_line.strip() and _leading_whitespace(scalar_line) <= item_indent:
                        break
                    scalar_lines.append(scalar_line)
                    scalar_index += 1
                items.append(_block_scalar(scalar_lines, item, item_indent))
                item_index = scalar_index
                continue
            if re.match(r"^[^\[\]{},]+:(?:\s|$)", item) and _has_indented_child(
                lines, item_index + 1, end, item_indent
            ):
                items.append("{")
                item_index += 1
                while (
                    converter_compatible
                    and item_index < end
                    and (not lines[item_index].strip() or _leading_whitespace(lines[item_index]) > item_indent)
                ):
                    item_index += 1
                continue
            items.append(_strip_quoted_scalar_comment(item))
            item_index += 1
        if items:
            values[field] = items
        else:
            values[field] = _continued_plain_scalar(lines, index + 1, end)
        index = item_index
    return values


def _leading_whitespace(line: str) -> int:
    return len(line) - len(line.lstrip())


def _quoted_scalar_is_closed(value: str) -> bool:
    return _quoted_scalar_end(value) is not None


def _quoted_scalar_end(value: str) -> int | None:
    quote = value[0] if value else ""
    if quote not in {'"', "'"}:
        return None
    index = 1
    while index < len(value):
        character = value[index]
        if quote == '"' and character == "\\":
            index += 2
            continue
        if quote == "'" and character == "'" and index + 1 < len(value):
            if value[index + 1] == "'":
                index += 2
                continue
        if character == quote:
            return index
        index += 1
    return None


def _strip_quoted_scalar_comment(value: str) -> str:
    end = _quoted_scalar_end(value)
    if end is None:
        return value
    remainder = value[end + 1 :]
    is_comment = bool(remainder) and remainder[0].isspace() and remainder.lstrip().startswith("#")
    return value[: end + 1] if is_comment else value


def _has_indented_child(lines: list[str], start: int, end: int, parent_indent: int) -> bool:
    for index in range(start, end):
        line = lines[index]
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        return _leading_whitespace(line) > parent_indent
    return False


def _continued_plain_scalar(lines: list[str], start: int, end: int) -> str:
    scalar_lines: list[str] = []
    index = start
    while index < end:
        line = lines[index]
        if line and not line[0].isspace():
            break
        if line.strip() and not line.lstrip().startswith("#"):
            normalized = line.strip()
            if re.match(r"^[^\[\]{},]+:(?:\s|$)", normalized):
                return ""
            scalar_lines.append(normalized)
        index += 1
    return "\n".join(scalar_lines)


def _is_yaml_boolean(value: str | list[str]) -> bool:
    return _decode_yaml_boolean(value) is not None


def _decode_yaml_boolean(value: str | list[str]) -> bool | None:
    if isinstance(value, list):
        return None
    decoded = str(value) if isinstance(value, _BlockScalar) else _decode_yaml_quoted_string(value.strip())
    normalized = (decoded if decoded is not None else strip_quotes(value)).strip().lower()
    return normalized == "true" if normalized in _YAML_BOOLEAN_VALUES else None


def _is_non_empty_yaml_string(value: str | list[str]) -> bool:
    return _is_non_empty_yaml_scalar_string(value, case_insensitive=False)


def _is_non_empty_yaml_scalar_string(
    value: str | list[str],
    *,
    case_insensitive: bool,
) -> bool:
    if isinstance(value, list):
        return False
    if isinstance(value, _BlockScalar):
        return bool(value.strip())
    normalized = value.strip()
    decoded = _decode_yaml_quoted_string(normalized)
    if decoded is not None:
        return bool(decoded.strip())
    keyword = normalized.lower() if case_insensitive else normalized
    if keyword in _YAML_NULL_VALUES or keyword in _YAML_BOOLEAN_VALUES:
        return False
    if _YAML_NUMBER_PATTERN.fullmatch(normalized):
        return False
    return bool(normalized)


def _is_text_array(value: str | list[str]) -> bool:
    if isinstance(value, _BlockScalar):
        return False
    if isinstance(value, list):
        return all(
            isinstance(item, _BlockScalar)
            or _is_non_empty_yaml_block_string(item)
            or _decode_yaml_quoted_string(item.strip()) is not None
            for item in value
        )
    if value.strip() == "[]":
        return True
    items = _parse_inline_array(value)
    return bool(items) and all(
        _is_non_empty_yaml_flow_string(item) or _decode_yaml_quoted_string(item.strip()) is not None for item in items
    )


def _is_non_empty_string_array(value: str | list[str]) -> bool:
    if isinstance(value, _BlockScalar):
        return False
    items = value if isinstance(value, list) else _parse_inline_array(value)
    if isinstance(value, list):
        return bool(items) and all(_is_non_empty_yaml_block_string(item) for item in items)
    return bool(items) and all(_is_non_empty_yaml_flow_string(item) for item in items)


def _is_non_empty_yaml_block_string(value: str) -> bool:
    if isinstance(value, _BlockScalar):
        return bool(value.strip())
    if value.strip().startswith(("[", "{")):
        return False
    return _is_non_empty_yaml_scalar_string(value, case_insensitive=False)


def _is_non_empty_yaml_flow_string(value: str) -> bool:
    normalized = value.strip()
    if normalized.startswith("*"):
        return False
    anchor = re.match(r"^&[^\s,\[\]{}]+\s+(.+)$", normalized, re.DOTALL)
    if anchor:
        return _is_non_empty_yaml_flow_string(anchor.group(1))
    tag = re.match(r"^!!([^\s,\[\]{}]+)(?:\s+(.+))?$", normalized, re.DOTALL)
    if tag:
        if tag.group(1) != "str" or tag.group(2) is None:
            return False
        tagged_value = tag.group(2).strip()
        decoded_tagged_value = _decode_yaml_quoted_string(tagged_value)
        normalized_tagged_value = decoded_tagged_value if decoded_tagged_value is not None else tagged_value
        return bool(normalized_tagged_value.strip())
    decoded = _decode_yaml_quoted_string(normalized)
    if decoded is not None:
        return bool(decoded.strip())
    if normalized.startswith(("[", "{")):
        return False
    if re.match(r"^[^\[\]{},]+:(?:\s|$)", normalized):
        return False
    if _YAML_FLOW_NUMBER_PATTERN.fullmatch(normalized):
        return False
    return _is_non_empty_yaml_scalar_string(normalized, case_insensitive=True)


def _parse_inline_array(value: str) -> list[str]:
    normalized = value.strip()
    if not (normalized.startswith("[") and normalized.endswith("]")):
        return []
    inner = normalized[1:-1].strip()
    if not inner:
        return []

    items: list[str] = []
    current: list[str] = []
    quote: str | None = None
    index = 0
    while index < len(inner):
        character = inner[index]
        if quote == '"' and character == "\\" and index + 1 < len(inner):
            current.extend((character, inner[index + 1]))
            index += 2
            continue
        if quote == "'" and character == "'" and index + 1 < len(inner):
            if inner[index + 1] == "'":
                current.extend((character, character))
                index += 2
                continue
        if character in {'"', "'"}:
            if quote is None:
                quote = character
            elif quote == character:
                quote = None
            current.append(character)
        elif character == "," and quote is None:
            items.append("".join(current).strip())
            current = []
        else:
            current.append(character)
        index += 1
    if quote is not None:
        return []
    final_item = "".join(current).strip()
    if final_item or not items or not inner.rstrip().endswith(","):
        items.append(final_item)
    return items


def _decode_yaml_quoted_string(value: str) -> str | None:
    if len(value) < 2 or value[0] != value[-1] or value[0] not in {'"', "'"}:
        return None
    inner = value[1:-1]
    if value[0] == "'":
        return inner.replace("''", "'")

    decoded: list[str] = []
    index = 0
    while index < len(inner):
        character = inner[index]
        if character != "\\":
            decoded.append(character)
            index += 1
            continue
        if index + 1 >= len(inner):
            return None
        escape = inner[index + 1]
        if escape == "\n":
            index += 2
            while index < len(inner) and inner[index] in {" ", "\t"}:
                index += 1
            continue
        if escape in _YAML_DOUBLE_QUOTE_ESCAPES:
            decoded.append(_YAML_DOUBLE_QUOTE_ESCAPES[escape])
            index += 2
            continue
        digits = _YAML_HEX_ESCAPE_LENGTHS.get(escape)
        if digits is None or index + 2 + digits > len(inner):
            return None
        raw_codepoint = inner[index + 2 : index + 2 + digits]
        if not re.fullmatch(r"[0-9a-fA-F]+", raw_codepoint):
            return None
        try:
            decoded.append(chr(int(raw_codepoint, 16)))
        except ValueError:
            return None
        index += 2 + digits
    return "".join(decoded)


def expected_invocation(
    frontmatter: dict[str, str],
    schema: dict[str, Any] | None = None,
) -> str:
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
    user_invocable = parse_frontmatter_bool(frontmatter, user_invocable_field)
    model_invocation_enabled = not parse_frontmatter_bool(
        frontmatter,
        disable_model_invocation_field,
    )
    if user_invocable and model_invocation_enabled:
        return "User, Auto"
    if user_invocable:
        return "User"
    if model_invocation_enabled:
        return "Background"
    return "Hidden"


def expected_arguments(
    frontmatter: dict[str, str],
    schema: dict[str, Any] | None = None,
) -> str:
    from .schema import skill_frontmatter_field_by_loader_property

    user_invocable_field = skill_frontmatter_field_by_loader_property(
        "userInvocable",
        "user-invocable",
        schema,
    )
    argument_hint_field = skill_frontmatter_field_by_loader_property(
        "argumentHint",
        "argument-hint",
        schema,
    )
    if not parse_frontmatter_bool(frontmatter, user_invocable_field):
        return "—"
    argument_hint = frontmatter.get(argument_hint_field)
    if is_empty_value(argument_hint):
        return "—"
    return strip_quotes(str(argument_hint))
