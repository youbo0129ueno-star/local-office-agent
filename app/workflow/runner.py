from __future__ import annotations

from pathlib import Path

from app.agents.agent import Agent
from app.agents.models import AgentDefinition, AgentInput, AgentOutput
from app.llm.base import LLMProvider
from app.workflow.models import WorkflowResult


class SequentialWorkflow:
    """Fixed sequential workflow for the MVP."""

    def __init__(
        self,
        agent_definitions: list[AgentDefinition],
        prompt_dir: Path,
        llm_provider: LLMProvider,
    ) -> None:
        self.agent_definitions = agent_definitions
        self.prompt_dir = prompt_dir
        self.llm_provider = llm_provider

    def run(self, user_request: str) -> WorkflowResult:
        if not user_request.strip():
            raise ValueError("User request must not be empty.")

        outputs: list[AgentOutput] = []

        for definition in self.agent_definitions:
            agent = Agent(
                definition=definition,
                prompt_dir=self.prompt_dir,
                llm_provider=self.llm_provider,
            )
            agent_input = AgentInput(
                user_request=user_request,
                previous_outputs=outputs,
            )
            outputs.append(agent.run(agent_input))

        final_summary = build_final_summary(user_request, outputs)

        return WorkflowResult(
            user_request=user_request,
            agent_outputs=outputs,
            final_summary=final_summary,
        )


def build_final_summary(user_request: str, outputs: list[AgentOutput]) -> str:
    sections = [
        "# Multi-Agent Workflow Result",
        "",
        "## Input",
        user_request,
        "",
        "## Agent Outputs",
    ]

    for output in outputs:
        content = _format_output_content(output)
        sections.extend(
            [
                "",
                f"### {output.role}: {output.name}",
                "",
                f"**Goal:** {output.goal}",
                "",
                content,
            ]
        )

    sections.extend(
        [
            "",
            "## Next Action",
            "上記のエージェント出力を基準に、最小スコープから次の具体アクションに着手してください。",
            "",
        ]
    )

    return "\n".join(sections)


def _format_output_content(output: AgentOutput) -> str:
    if output.role == "CEO" and '"selected_roles"' in output.content:
        return "CEOのルーティングJSONはログに保存されています。実行方針は次のExecutionBriefを参照してください。"

    return output.content
