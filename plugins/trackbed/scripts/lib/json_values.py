"""Narrow decoded JSON values before reading their fields."""

from __future__ import annotations

from typing import Dict  # noqa: UP035 - Python 3.8 runtime alias

JsonObject = Dict[str, object]  # noqa: UP006 - evaluated at runtime on Python 3.8


class JsonShapeError(ValueError):
    """A decoded JSON value does not match the expected shape."""


def object_value(value: object, field: str) -> JsonObject:
    """Require a mapping value."""
    if not isinstance(value, dict):
        raise JsonShapeError(f"{field} is not an object")
    return value


def object_field(obj: JsonObject, key: str) -> JsonObject:
    """Read an optional object field, rejecting a present wrong-shaped value."""
    if key not in obj:
        return {}
    return object_value(obj[key], key)


def list_value(value: object, field: str) -> list[object]:
    """Require a list value."""
    if not isinstance(value, list):
        raise JsonShapeError(f"{field} is not a list")
    return value


def object_list_value(value: object, field: str) -> list[JsonObject]:
    """Require a list whose elements are all mappings."""
    return [object_value(item, f"{field}[]") for item in list_value(value, field)]


def object_list_field(obj: JsonObject, key: str) -> list[JsonObject]:
    """Read an optional list-of-objects field."""
    if key not in obj:
        return []
    return object_list_value(obj[key], key)


def string_value(value: object, field: str) -> str:
    """Require a string value."""
    if not isinstance(value, str):
        raise JsonShapeError(f"{field} is not a string")
    return value


def int_value(value: object, field: str) -> int:
    """Require an integer value."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise JsonShapeError(f"{field} is not an integer")
    return value


def bool_value(value: object, field: str) -> bool:
    """Require a boolean value."""
    if not isinstance(value, bool):
        raise JsonShapeError(f"{field} is not a boolean")
    return value


def string_field(obj: JsonObject, key: str, default: str = "") -> str:
    """Read an optional checked string field."""
    if key not in obj:
        return default
    return string_value(obj[key], key)


def string_list_field(obj: JsonObject, key: str) -> list[str]:
    """Read an optional list whose elements are all strings."""
    if key not in obj:
        return []
    return [string_value(item, f"{key}[]") for item in list_value(obj[key], key)]


def as_object(value: object) -> JsonObject:
    """Return a mapping unchanged and anything else as an empty one."""
    return value if isinstance(value, dict) else {}


def as_list(value: object) -> list[object]:
    """Return a list unchanged and anything else as an empty one."""
    return value if isinstance(value, list) else []


def as_str(value: object) -> str:
    """Return a string unchanged and anything else as an empty one."""
    return value if isinstance(value, str) else ""
