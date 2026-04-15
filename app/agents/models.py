from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class AgentDefinition:
    """Configuration for one role-based agent."""

    name: str
    role: str
    goal: str
    prompt_template: str
    when_to_use: str = ""
    always_run: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AgentDefinition":
        required_fields = ("name", "role", "goal", "prompt_template")
        missing = [field for field in required_fields if not data.get(field)]
        if missing:
            raise ValueError(f"Agent definition is missing fields: {', '.join(missing)}")

        return cls(
            name=str(data["name"]),
            role=str(data["role"]),
            goal=str(data["goal"]),
            prompt_template=str(data["prompt_template"]),
            when_to_use=str(data.get("when_to_use", "")),
            always_run=bool(data.get("always_run", False)),
        )


@dataclass(frozen=True)
class AgentInput:
    """Input passed to an agent during workflow execution."""

    user_request: str
    previous_outputs: list["AgentOutput"]


@dataclass(frozen=True)
class AgentOutput:
    """Output produced by one agent."""

    name: str
    role: str
    goal: str
    content: str

    def to_dict(self) -> dict[str, str]:
        return {
            "name": self.name,
            "role": self.role,
            "goal": self.goal,
            "content": self.content,
        }


@dataclass(frozen=True)
class PromptTemplate:
    """Prompt template loaded from a markdown file."""

    path: Path
    content: str
