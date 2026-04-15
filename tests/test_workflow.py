from pathlib import Path
import sys

from app.agents.loader import load_agent_definitions
from app.llm.base import LLMProvider
from app.llm.factory import create_llm_provider
from app.llm.mock import MockLLMProvider
from app.llm.ollama import OllamaProvider
from app.tools.permissions import CommandPolicy
from app.tools.filesystem import WorkspaceFilesystem
from app.workflow.ceo_chat import CEOConversationSession
from app.workflow.coding_runner import CodingAgentRunner, parse_coding_response
from app.workflow.dev_session import DevSession
from app.workflow.runner import SequentialWorkflow
from app.workflow.smart_runner import SmartWorkflow, parse_routing_decision


class StaticCodingProvider(LLMProvider):
    def generate(self, role: str, system_prompt: str, user_input: str) -> str:
        return """
        {
          "summary": "Write sample file.",
          "file_changes": [
            {
              "path": "generated.txt",
              "reason": "Verify apply path",
              "content": "generated"
            }
          ]
        }
        """


class StaticEditProvider(LLMProvider):
    def generate(self, role: str, system_prompt: str, user_input: str) -> str:
        return """
        {
          "summary": "Edit sample file.",
          "edits": [
            {
              "path": "sample.txt",
              "reason": "Verify search replace",
              "find": "old",
              "replace": "new"
            }
          ],
          "file_changes": []
        }
        """


def test_sequential_workflow_runs_all_default_agents() -> None:
    agents = load_agent_definitions(Path("app/config/agents.yaml"))
    workflow = SequentialWorkflow(
        agent_definitions=agents,
        prompt_dir=Path("app/prompts"),
        llm_provider=MockLLMProvider(),
    )

    result = workflow.run("Markdownノートアプリの仕様を考えて")

    assert result.user_request == "Markdownノートアプリの仕様を考えて"
    assert [output.role for output in result.agent_outputs] == [
        "CEO",
        "PM",
        "Engineer",
        "Reviewer",
        "QA",
    ]
    assert "Multi-Agent Workflow Result" in result.final_summary
    assert "Markdownノートアプリ" in result.final_summary


def test_create_ollama_provider() -> None:
    provider = create_llm_provider(
        provider_name="ollama",
        model="gpt-oss:20b",
        ollama_url="http://localhost:11434",
    )

    assert isinstance(provider, OllamaProvider)
    assert provider.model == "gpt-oss:20b"


def test_smart_workflow_runs_only_selected_agents() -> None:
    agents = load_agent_definitions(Path("app/config/agents.yaml"))
    workflow = SmartWorkflow(
        agent_definitions=agents,
        prompt_dir=Path("app/prompts"),
        llm_provider=MockLLMProvider(),
    )

    result = workflow.run("コードをレビューしてリスクを確認して")

    assert [output.role for output in result.agent_outputs] == [
        "CEO",
        "ExecutionBrief",
        "Engineer",
        "Reviewer",
    ]
    assert "Execution Brief" in result.final_summary


def test_parse_routing_decision_falls_back_to_all_roles() -> None:
    decision = parse_routing_decision(
        content="not json",
        available_roles=["PM", "Engineer", "Reviewer", "QA"],
    )

    assert decision.selected_roles == ["PM", "Engineer", "Reviewer", "QA"]
    assert decision.objective
    assert decision.success_criteria


def test_parse_routing_decision_reads_execution_brief_fields() -> None:
    decision = parse_routing_decision(
        content="""
        {
          "selected_roles": ["Engineer"],
          "skipped_roles": ["PM", "Reviewer", "QA"],
          "reason": "small coding task",
          "objective": "READMEを改善する",
          "success_criteria": ["READMEに説明がある"],
          "deliverables": ["README diff"],
          "constraints": ["小さく直す"],
          "handoff": {"Engineer": "READMEだけ変更する"}
        }
        """,
        available_roles=["PM", "Engineer", "Reviewer", "QA"],
    )

    assert decision.selected_roles == ["Engineer"]
    assert decision.objective == "READMEを改善する"
    assert decision.handoff["Engineer"] == "READMEだけ変更する"


def test_ceo_conversation_session_builds_workflow_request() -> None:
    agents = load_agent_definitions(Path("app/config/agents.yaml"))
    session = CEOConversationSession(
        agent_definitions=agents,
        prompt_dir=Path("app/prompts"),
        llm_provider=MockLLMProvider(),
    )

    output = session.respond("TODOアプリの実装方針を相談したい")
    workflow_request = session.build_workflow_request()

    assert output.role == "CEO"
    assert "実行候補" in output.content
    assert "Consolidated User Request" in workflow_request
    assert "TODOアプリ" in workflow_request


def test_parse_coding_response_reads_file_changes() -> None:
    raw = """
    {
      "summary": "Add a hello file.",
      "file_changes": [
        {
          "path": "hello.txt",
          "reason": "Sample change",
          "content": "hello"
        }
      ]
    }
    """

    summary, changes, edits, errors = parse_coding_response(raw)

    assert summary == "Add a hello file."
    assert errors == []
    assert len(changes) == 1
    assert edits == []
    assert changes[0].path == "hello.txt"


def test_parse_coding_response_reads_search_replace_edits() -> None:
    raw = """
    {
      "summary": "Edit README.",
      "edits": [
        {
          "path": "README.md",
          "reason": "Improve title",
          "find": "Old",
          "replace": "New"
        }
      ],
      "file_changes": []
    }
    """

    summary, changes, edits, errors = parse_coding_response(raw)

    assert summary == "Edit README."
    assert changes == []
    assert errors == []
    assert edits[0].path == "README.md"


def test_coding_runner_mock_dry_run_does_not_write(tmp_path) -> None:
    (tmp_path / "README.md").write_text("# Sample\n", encoding="utf-8")
    runner = CodingAgentRunner(
        workspace=tmp_path,
        prompt_dir=Path("app/prompts"),
        llm_provider=MockLLMProvider(),
    )

    result = runner.run("READMEを改善して", apply_changes=False)

    assert result.applied is False
    assert result.file_changes == []
    assert (tmp_path / "README.md").read_text(encoding="utf-8") == "# Sample\n"


def test_coding_runner_apply_writes_inside_workspace(tmp_path) -> None:
    runner = CodingAgentRunner(
        workspace=tmp_path,
        prompt_dir=Path("app/prompts"),
        llm_provider=StaticCodingProvider(),
    )

    result = runner.run("generated.txtを作って", apply_changes=True)

    assert result.applied is True
    assert result.applied_paths == ["generated.txt"]
    assert (tmp_path / "generated.txt").read_text(encoding="utf-8") == "generated"


def test_coding_runner_apply_search_replace(tmp_path) -> None:
    (tmp_path / "sample.txt").write_text("old value", encoding="utf-8")
    runner = CodingAgentRunner(
        workspace=tmp_path,
        prompt_dir=Path("app/prompts"),
        llm_provider=StaticEditProvider(),
    )

    result = runner.run("sampleを直して", apply_changes=True)

    assert result.applied is True
    assert result.applied_paths == ["sample.txt"]
    assert (tmp_path / "sample.txt").read_text(encoding="utf-8") == "new value"


def test_dev_session_rejects_unlisted_shell_command(tmp_path) -> None:
    session = DevSession(
        workspace=tmp_path,
        prompt_dir=Path("app/prompts"),
        llm_provider=MockLLMProvider(),
    )

    result = session.run_test("rm -rf .")

    assert result.allowed is False
    assert "block" in result.error


def test_dev_session_runs_approved_command(tmp_path) -> None:
    session = DevSession(
        workspace=tmp_path,
        prompt_dir=Path("app/prompts"),
        llm_provider=MockLLMProvider(),
    )

    result = session.run_approved_command("python3 -c 'print(123)'")

    assert result.allowed is True
    assert result.returncode == 0
    assert result.stdout.strip() == "123"


def test_command_policy_loads_yaml(tmp_path) -> None:
    config = tmp_path / "permissions.yaml"
    config.write_text(
        """
commands:
  safe:
    - "python3 -m pytest"
  ask:
    - "python3"
  block:
    - "rm"
""",
        encoding="utf-8",
    )

    policy = CommandPolicy.load(config)

    assert policy.decide(["python3", "-m", "pytest", "tests"]) == "safe"
    assert policy.decide(["python3", "-c", "print(123)"]) == "ask"
    assert policy.decide(["rm", "-rf", "."]) == "block"


def test_dev_session_blocks_approved_command_when_policy_blocks(tmp_path) -> None:
    session = DevSession(
        workspace=tmp_path,
        prompt_dir=Path("app/prompts"),
        llm_provider=MockLLMProvider(),
    )

    result = session.run_approved_command("rm -rf .")

    assert result.allowed is False
    assert "blocked" in result.error


def test_dev_session_diff_reports_non_git_workspace(tmp_path) -> None:
    session = DevSession(
        workspace=tmp_path,
        prompt_dir=Path("app/prompts"),
        llm_provider=MockLLMProvider(),
    )

    result = session.diff()

    assert result.allowed is True
    assert result.returncode == 1
    assert "not inside a git repository" in result.error


def test_dev_session_applies_last_proposal(tmp_path) -> None:
    session = DevSession(
        workspace=tmp_path,
        prompt_dir=Path("app/prompts"),
        llm_provider=StaticCodingProvider(),
    )

    proposal = session.propose("generated.txtを作って")
    applied = session.apply_last()

    assert proposal.applied is False
    assert applied.applied is True
    assert (tmp_path / "generated.txt").read_text(encoding="utf-8") == "generated"


def test_dev_session_fix_uses_previous_request(tmp_path) -> None:
    session = DevSession(
        workspace=tmp_path,
        prompt_dir=Path("app/prompts"),
        llm_provider=StaticCodingProvider(),
    )

    session.propose("generated.txtを作って")
    test_result = session.run_test("python3 -m pytest tests")
    fix_result = session.fix(extra_instruction="失敗原因を直して")

    assert test_result.allowed is True
    assert "直前の開発依頼" in fix_result.request
    assert "generated.txtを作って" in fix_result.request


def test_dev_session_review_and_qa_return_text(tmp_path) -> None:
    session = DevSession(
        workspace=tmp_path,
        prompt_dir=Path("app/prompts"),
        llm_provider=MockLLMProvider(),
    )

    review = session.review()
    qa = session.qa()

    assert "指摘" in review
    assert "受け入れ条件" in qa


def test_dev_session_autofix_stops_when_tests_pass(tmp_path) -> None:
    policy = CommandPolicy(
        safe_prefixes=[[sys.executable, "-m", "pytest"]],
        ask_prefixes=[],
        block_prefixes=[],
    )
    session = DevSession(
        workspace=Path("."),
        prompt_dir=Path("app/prompts"),
        llm_provider=MockLLMProvider(),
        command_policy=policy,
    )

    logs = session.autofix(
        test_command=f"{sys.executable} -m pytest --version",
        max_steps=1,
    )

    assert any("tests passed" in item for item in logs)


def test_dev_session_chat_returns_idea_response(tmp_path) -> None:
    session = DevSession(
        workspace=tmp_path,
        prompt_dir=Path("app/prompts"),
        llm_provider=MockLLMProvider(),
    )

    response = session.chat("こんにちは。アイデア出しをしたい")

    assert "相談として受け取りました" in response
    assert "/code" in response


def test_workspace_context_respects_total_char_limit(tmp_path) -> None:
    (tmp_path / "README.md").write_text("alpha\n" * 2000, encoding="utf-8")
    filesystem = WorkspaceFilesystem(tmp_path)

    contexts = filesystem.read_context(
        request="README alpha",
        max_files=1,
        max_total_chars=500,
    )

    assert len(contexts) == 1
    assert len(contexts[0].content) <= 520
    assert contexts[0].truncated is True
