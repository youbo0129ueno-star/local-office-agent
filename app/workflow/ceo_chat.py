from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.agents.agent import Agent
from app.agents.models import AgentDefinition, AgentInput, AgentOutput
from app.llm.base import LLMProvider


@dataclass(frozen=True)
class ConversationMessage:
    """One message in the CEO conversation."""

    speaker: str
    content: str


class CEOConversationSession:
    """Interactive session where the user first discusses the request with CEO."""

    def __init__(
        self,
        agent_definitions: list[AgentDefinition],
        prompt_dir: Path,
        llm_provider: LLMProvider,
    ) -> None:
        self.agent_definitions = agent_definitions
        self.prompt_dir = prompt_dir
        self.llm_provider = llm_provider
        self.messages: list[ConversationMessage] = []

    def respond(self, user_message: str) -> AgentOutput:
        if not user_message.strip():
            raise ValueError("User message must not be empty.")

        self.messages.append(ConversationMessage(speaker="User", content=user_message))

        ceo_definition = self._build_conversation_ceo_definition()
        ceo_agent = Agent(
            definition=ceo_definition,
            prompt_dir=self.prompt_dir,
            llm_provider=self.llm_provider,
        )
        output = ceo_agent.run(
            AgentInput(
                user_request=user_message,
                previous_outputs=[self._conversation_context()],
            )
        )

        self.messages.append(ConversationMessage(speaker="CEO", content=output.content))
        return output

    def build_workflow_request(self) -> str:
        if not self.messages:
            raise ValueError("Cannot run workflow before the CEO conversation starts.")

        user_messages = [
            message.content for message in self.messages if message.speaker == "User"
        ]
        user_summary = "\n".join(f"- {message}" for message in user_messages)
        latest_ceo_message = next(
            (
                message.content
                for message in reversed(self.messages)
                if message.speaker == "CEO"
            ),
            "",
        )
        execution_candidates = _extract_execution_candidates(latest_ceo_message)

        return "\n".join(
            [
                "CEOとの事前対話で固めたユーザー要求をもとに、必要なエージェントを選び実行してください。",
                "",
                "# Consolidated User Request",
                user_summary,
                "",
                "# CEO Suggested Agents",
                execution_candidates or "明示なし",
            ]
        )

    def _find_ceo(self) -> AgentDefinition:
        for definition in self.agent_definitions:
            if definition.role.lower() == "ceo":
                return definition

        raise ValueError("CEO conversation requires an agent with role 'CEO'.")

    def _build_conversation_ceo_definition(self) -> AgentDefinition:
        ceo = self._find_ceo()
        return AgentDefinition(
            name=ceo.name,
            role=ceo.role,
            goal="ユーザーと対話し、要求、制約、優先度、次に実行すべきエージェントを明確にする",
            prompt_template="ceo_conversation.md",
            when_to_use=ceo.when_to_use,
            always_run=True,
        )

    def _conversation_context(self) -> AgentOutput:
        if not self.messages:
            content = "まだ対話履歴はありません。"
        else:
            content = "\n".join(
                f"{message.speaker}: {message.content}" for message in self.messages
            )

        return AgentOutput(
            name="CEOConversation",
            role="ConversationHistory",
            goal="CEOとユーザーの対話履歴",
            content=content,
        )


def _extract_execution_candidates(content: str) -> str:
    lines = content.splitlines()
    candidates: list[str] = []
    in_section = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("実行候補"):
            in_section = True
            continue
        if in_section and not stripped:
            break
        if in_section and stripped.startswith("-"):
            candidates.append(stripped)

    return "\n".join(candidates)
