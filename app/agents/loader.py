from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from app.agents.models import AgentDefinition


def load_agent_definitions(config_path: Path) -> list[AgentDefinition]:
    """Load agent definitions from YAML or JSON."""

    if not config_path.exists():
        raise FileNotFoundError(f"Agent config not found: {config_path}")

    raw_text = config_path.read_text(encoding="utf-8")
    data = _parse_config(config_path, raw_text)
    agents_data = data.get("agents")

    if not isinstance(agents_data, list) or not agents_data:
        raise ValueError("Agent config must contain a non-empty 'agents' list.")

    return [AgentDefinition.from_dict(item) for item in agents_data]


def _parse_config(config_path: Path, raw_text: str) -> dict[str, Any]:
    suffix = config_path.suffix.lower()

    if suffix in {".yaml", ".yml"}:
        loaded = yaml.safe_load(raw_text)
    elif suffix == ".json":
        loaded = json.loads(raw_text)
    else:
        raise ValueError("Agent config must be YAML or JSON.")

    if not isinstance(loaded, dict):
        raise ValueError("Agent config root must be an object.")

    return loaded

