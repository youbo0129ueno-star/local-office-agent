from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.agents.agent import Agent
from app.agents.models import AgentDefinition, AgentInput, AgentOutput
from app.llm.base import LLMProvider
from app.workflow.models import WorkflowResult
from app.workflow.runner import build_final_summary


@dataclass(frozen=True)
class RoutingDecision:
    """Decision returned by the CEO router."""

    selected_roles: list[str]
    skipped_roles: list[str]
    reason: str
    objective: str
    success_criteria: list[str]
    deliverables: list[str]
    constraints: list[str]
    handoff: dict[str, str]

    def to_brief_markdown(self) -> str:
        sections = [
            "# Execution Brief",
            "",
            f"Reason: {self.reason}",
            "",
            f"Objective: {self.objective}",
            "",
            "Success Criteria:",
        ]
        sections.extend(f"- {item}" for item in self.success_criteria)
        sections.extend(["", "Deliverables:"])
        sections.extend(f"- {item}" for item in self.deliverables)
        sections.extend(["", "Constraints:"])
        sections.extend(f"- {item}" for item in self.constraints)
        sections.extend(["", "Role Handoff:"])
        for role, instruction in self.handoff.items():
            sections.append(f"- {role}: {instruction}")
        return "\n".join(sections)


class SmartWorkflow:
    """Run CEO first, then only the agents selected by CEO."""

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

        ceo_definition = self._find_ceo()
        candidates = [
            definition
            for definition in self.agent_definitions
            if definition.role.lower() != "ceo"
        ]

        ceo_output = self._run_ceo_router(
            definition=ceo_definition,
            user_request=user_request,
            candidates=candidates,
        )
        decision = parse_routing_decision(
            ceo_output.content,
            available_roles=[definition.role for definition in candidates],
        )

        brief_output = AgentOutput(
            name="CEO",
            role="ExecutionBrief",
            goal="後続エージェントの判断軸と成果物を揃える",
            content=decision.to_brief_markdown(),
        )
        outputs: list[AgentOutput] = [ceo_output, brief_output]
        selected_definitions = [
            definition
            for definition in candidates
            if definition.role in decision.selected_roles
        ]

        for definition in selected_definitions:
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

    def _find_ceo(self) -> AgentDefinition:
        for definition in self.agent_definitions:
            if definition.role.lower() == "ceo":
                return definition

        raise ValueError("Smart workflow requires an agent with role 'CEO'.")

    def _run_ceo_router(
        self,
        definition: AgentDefinition,
        user_request: str,
        candidates: list[AgentDefinition],
    ) -> AgentOutput:
        routing_context = AgentOutput(
            name="Workflow",
            role="RoutingContext",
            goal="CEOが後続エージェントを選ぶための候補一覧",
            content=format_agent_candidates(candidates),
        )
        router_definition = AgentDefinition(
            name=definition.name,
            role=definition.role,
            goal="開発要求を確認し、実行すべき後続エージェントをJSONで選択する",
            prompt_template="ceo_router.md",
            when_to_use=definition.when_to_use,
            always_run=True,
        )
        agent = Agent(
            definition=router_definition,
            prompt_dir=self.prompt_dir,
            llm_provider=self.llm_provider,
        )
        return agent.run(
            AgentInput(
                user_request=user_request,
                previous_outputs=[routing_context],
            )
        )


def format_agent_candidates(candidates: list[AgentDefinition]) -> str:
    lines = []
    for definition in candidates:
        when_to_use = definition.when_to_use or "明示なし"
        lines.append(
            "\n".join(
                [
                    f"- role: {definition.role}",
                    f"  name: {definition.name}",
                    f"  goal: {definition.goal}",
                    f"  when_to_use: {when_to_use}",
                ]
            )
        )

    return "\n".join(lines)


def parse_routing_decision(
    content: str,
    available_roles: list[str],
) -> RoutingDecision:
    data = _load_json_object(content)
    available_set = set(available_roles)

    raw_selected_roles = data.get("selected_roles", available_roles)
    selected_roles = [
        str(role)
        for role in raw_selected_roles
        if str(role) in available_set
    ]

    if not selected_roles:
        selected_roles = available_roles

    skipped_roles = [role for role in available_roles if role not in selected_roles]
    reason = str(data.get("reason", "CEO routing decision."))
    objective = str(data.get("objective", "ユーザー要求を前進させる。"))
    success_criteria = _string_list(
        data.get("success_criteria"),
        default=["次の具体アクションが判断できる。"],
    )
    deliverables = _string_list(
        data.get("deliverables"),
        default=["選択された担当ごとの出力。"],
    )
    constraints = _string_list(
        data.get("constraints"),
        default=["不要な作業を増やさない。"],
    )
    handoff = _string_dict(data.get("handoff"))

    return RoutingDecision(
        selected_roles=selected_roles,
        skipped_roles=skipped_roles,
        reason=reason,
        objective=objective,
        success_criteria=success_criteria,
        deliverables=deliverables,
        constraints=constraints,
        handoff=handoff,
    )


def _string_list(value: Any, default: list[str]) -> list[str]:
    if not isinstance(value, list):
        return default

    items = [str(item).strip() for item in value if str(item).strip()]
    return items or default


def _string_dict(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}

    return {
        str(key).strip(): str(item).strip()
        for key, item in value.items()
        if str(key).strip() and str(item).strip()
    }


def _load_json_object(content: str) -> dict[str, Any]:
    try:
        loaded = json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, flags=re.DOTALL)
        if not match:
            return {}
        try:
            loaded = json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}

    if not isinstance(loaded, dict):
        return {}

    return loaded
