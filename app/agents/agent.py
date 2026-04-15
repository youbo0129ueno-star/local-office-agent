from __future__ import annotations

from pathlib import Path

from app.agents.models import AgentDefinition, AgentInput, AgentOutput
from app.llm.base import LLMProvider


class Agent:
    """Runtime wrapper around an agent definition and prompt template."""

    def __init__(
        self,
        definition: AgentDefinition,
        prompt_dir: Path,
        llm_provider: LLMProvider,
    ) -> None:
        self.definition = definition
        self.prompt_dir = prompt_dir
        self.llm_provider = llm_provider

    def run(self, agent_input: AgentInput) -> AgentOutput:
        prompt = self._build_prompt(agent_input)
        content = self.llm_provider.generate(
            role=self.definition.role,
            system_prompt=prompt,
            user_input=agent_input.user_request,
        )

        return AgentOutput(
            name=self.definition.name,
            role=self.definition.role,
            goal=self.definition.goal,
            content=content,
        )

    def _build_prompt(self, agent_input: AgentInput) -> str:
        template_path = self.prompt_dir / self.definition.prompt_template
        if not template_path.exists():
            raise FileNotFoundError(f"Prompt template not found: {template_path}")

        template = template_path.read_text(encoding="utf-8")
        previous_context = _format_previous_outputs(agent_input.previous_outputs)

        return template.format(
            name=self.definition.name,
            role=self.definition.role,
            goal=self.definition.goal,
            user_request=agent_input.user_request,
            previous_context=previous_context,
        )


def _format_previous_outputs(outputs: list[AgentOutput]) -> str:
    if not outputs:
        return "前段の出力はまだありません。"

    sections = []
    for output in outputs:
        sections.append(
            "\n".join(
                [
                    f"## {output.role}: {output.name}",
                    output.content,
                ]
            )
        )

    return "\n\n".join(sections)

