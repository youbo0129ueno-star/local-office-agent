from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml


PermissionAction = Literal["safe", "ask", "block"]


DEFAULT_SAFE_PREFIXES = [
    ["python", "-m", "pytest"],
    ["python3", "-m", "pytest"],
    ["pytest"],
    ["npm", "test"],
    ["npm", "run", "test"],
    ["git", "status"],
    ["git", "diff"],
]

DEFAULT_ASK_PREFIXES = [
    ["python"],
    ["python3"],
    ["npm"],
    ["git"],
    ["ls"],
]

DEFAULT_BLOCK_PREFIXES = [
    ["rm"],
    ["sudo"],
    ["curl"],
    ["wget"],
    ["chmod"],
    ["chown"],
    ["mv"],
]


@dataclass(frozen=True)
class CommandPolicy:
    """Command permission policy loaded from YAML."""

    safe_prefixes: list[list[str]]
    ask_prefixes: list[list[str]]
    block_prefixes: list[list[str]]

    @classmethod
    def default(cls) -> "CommandPolicy":
        return cls(
            safe_prefixes=DEFAULT_SAFE_PREFIXES,
            ask_prefixes=DEFAULT_ASK_PREFIXES,
            block_prefixes=DEFAULT_BLOCK_PREFIXES,
        )

    @classmethod
    def load(cls, path: Path | None) -> "CommandPolicy":
        if path is None or not path.exists():
            return cls.default()

        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict):
            raise ValueError("Permissions config root must be an object.")

        commands = data.get("commands", {})
        if not isinstance(commands, dict):
            raise ValueError("Permissions config must contain a commands object.")

        return cls(
            safe_prefixes=_load_prefixes(commands, "safe", DEFAULT_SAFE_PREFIXES),
            ask_prefixes=_load_prefixes(commands, "ask", DEFAULT_ASK_PREFIXES),
            block_prefixes=_load_prefixes(commands, "block", DEFAULT_BLOCK_PREFIXES),
        )

    def decide(self, args: list[str]) -> PermissionAction:
        if _matches_any(args, self.block_prefixes):
            return "block"
        if _matches_any(args, self.safe_prefixes):
            return "safe"
        if _matches_any(args, self.ask_prefixes):
            return "ask"
        return "ask"


def _load_prefixes(
    data: dict[str, Any],
    key: str,
    default: list[list[str]],
) -> list[list[str]]:
    raw = data.get(key, default)
    if not isinstance(raw, list):
        raise ValueError(f"commands.{key} must be a list.")

    prefixes: list[list[str]] = []
    for item in raw:
        if isinstance(item, str):
            prefixes.append(item.split())
        elif isinstance(item, list) and all(isinstance(part, str) for part in item):
            prefixes.append(item)
        else:
            raise ValueError(f"commands.{key} entries must be strings or string lists.")

    return prefixes


def _matches_any(args: list[str], prefixes: list[list[str]]) -> bool:
    return any(args[: len(prefix)] == prefix for prefix in prefixes)

