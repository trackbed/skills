"""Field validation shared by interview questions and evidence figures."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    from json_values import JsonObject

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")


class Labelled(TypedDict):
    """A thing a person picks between. Its `id` is unique within the list it was read from."""

    id: str
    label: str
    description: str


class Problems:
    """What is wrong with a file, one line per problem, each naming where it is."""

    def __init__(self) -> None:
        self.items: list[str] = []

    def add(self, where: str, message: str) -> None:
        self.items.append(f"{where}: {message}")


def _keys(raw: JsonObject, allowed: tuple[str, ...], where: str, problems: Problems) -> None:
    """Report every field outside `allowed`, so a misspelled one is not silently dropped."""
    for key in raw:
        if key not in allowed:
            problems.add(where, f"has an unknown field `{key}`; the fields here are {', '.join(allowed)}")


def text_of(raw: object, where: str, problems: Problems, *, limit: int, required: bool = True) -> str:
    """The trimmed text. Text over `limit` is reported and still returned whole; a value of another type gives ""."""
    if raw is None and not required:
        return ""
    if not isinstance(raw, str):
        problems.add(where, "must be text" if required else "must be text when given")
        return ""
    value = raw.strip()
    if not value and required:
        problems.add(where, "must not be empty")
    if len(value) > limit:
        problems.add(where, f"is {len(value)} characters; keep it within {limit}")
    return value


def _texts(raw: object, where: str, problems: Problems, *, limit: int, most: int) -> list[str]:
    """One paragraph or a list of them, as a list."""
    if raw is None:
        return []
    values = raw if isinstance(raw, list) else [raw]
    if len(values) > most:
        problems.add(where, f"has {len(values)} entries; keep it within {most}")
    return [
        text
        for index, value in enumerate(values)
        if (text := text_of(value, f"{where}[{index}]", problems, limit=limit))
    ]


def _ident(raw: object, where: str, problems: Problems) -> str:
    if not isinstance(raw, str) or not ID_RE.match(raw):
        problems.add(where, "must be a short id of lowercase letters, digits, and hyphens")
        return ""
    return raw


def _integer(raw: object, where: str, problems: Problems, *, low: int, high: int, default: int | None = None) -> int:
    """A whole number in range. A bad value is reported and read as `low`; without a `default`, so is a missing one."""
    if raw is None and default is not None:
        return default
    if not isinstance(raw, int) or isinstance(raw, bool) or not low <= raw <= high:
        problems.add(where, f"must be a whole number from {low} to {high}")
        return low
    return raw


def _flag(raw: object, where: str, problems: Problems, *, default: bool) -> bool:
    if raw is None:
        return default
    if not isinstance(raw, bool):
        problems.add(where, "must be true or false")
        return default
    return raw


def _objects(raw: object, where: str, problems: Problems, *, low: int, high: int) -> list[JsonObject]:
    """Every entry of a list of objects, even when there are too few or too many; none when any is not an object."""
    if not isinstance(raw, list) or not all(isinstance(entry, dict) for entry in raw):
        problems.add(where, "must be a list of objects")
        return []
    if not low <= len(raw) <= high:
        problems.add(where, f"has {len(raw)} entries; it takes {low} to {high}")
    return list(raw)


def _labelled_entries(
    raw: object, where: str, problems: Problems, *, low: int, high: int, extra: tuple[str, ...] = ()
) -> list[tuple[JsonObject, Labelled]]:
    """Each labelled thing beside the entry it was read from, whose `extra` fields the caller still has to read."""
    result: list[tuple[JsonObject, Labelled]] = []
    seen: set[str] = set()
    for index, entry in enumerate(_objects(raw, where, problems, low=low, high=high)):
        here = f"{where}[{index}]"
        _keys(entry, ("id", "label", "description", *extra), here, problems)
        ident = _ident(entry.get("id"), f"{here}.id", problems)
        if ident in seen:
            problems.add(f"{here}.id", f"`{ident}` is used twice")
        seen.add(ident)
        labelled: Labelled = {
            "id": ident,
            "label": text_of(entry.get("label"), f"{here}.label", problems, limit=160),
            "description": text_of(
                entry.get("description"), f"{here}.description", problems, limit=600, required=False
            ),
        }
        result.append((entry, labelled))
    return result


def _labelled(raw: object, where: str, problems: Problems, *, low: int, high: int) -> list[Labelled]:
    """A list of things a person picks between: each has an id, a label, and maybe a description."""
    return [labelled for _, labelled in _labelled_entries(raw, where, problems, low=low, high=high)]
