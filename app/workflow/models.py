from __future__ import annotations

from dataclasses import dataclass

from app.agents.models import AgentOutput


@dataclass(frozen=True)
class WorkflowResult:
    """Result of one workflow run."""

    user_request: str
    agent_outputs: list[AgentOutput]
    final_summary: str

    def to_dict(self) -> dict[str, object]:
        return {
            "input": self.user_request,
            "agent_outputs": [output.to_dict() for output in self.agent_outputs],
            "final_summary": self.final_summary,
        }

