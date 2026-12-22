from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ..registry_types import Registry
from ..schema import ContractSchema


@dataclass(frozen=True)
class LintContext:
    root: Path
    registry: Registry
    schema: ContractSchema


@dataclass
class CheckResult:
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # Compare entries beyond display limits and print them if comparison is unavailable.
    overflow: list[str] = field(default_factory=list)

    def add_ranked_warning(self, index: int, limit: int, warning: str) -> None:
        target = self.warnings if index < limit else self.overflow
        target.append(warning)


@dataclass(frozen=True)
class TextContractInventory:
    glob: str
    marker: str


@dataclass(frozen=True)
class TextContract:
    label: str
    extract_regex: str
    paths: tuple[str, ...]
    normalizer: str | None
    inventory: TextContractInventory | None


CheckFunc = Callable[[LintContext], CheckResult]
