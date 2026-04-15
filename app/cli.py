from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer

from app.agents.loader import load_agent_definitions
from app.config.project import ProjectConfig
from app.llm.factory import create_llm_provider
from app.storage.coding_storage import CodingRunStorage
from app.storage.run_storage import RunStorage
from app.tools.permissions import CommandPolicy
from app.workflow.ceo_chat import CEOConversationSession
from app.workflow.coding_runner import CodingAgentRunner
from app.workflow.dev_session import DevSession
from app.workflow.runner import SequentialWorkflow
from app.workflow.smart_runner import SmartWorkflow


app = typer.Typer(help="Run a local role-based multi-agent workflow.")

DEFAULT_AGENT_CONFIG = Path("app/config/agents.yaml")
DEFAULT_PROMPT_DIR = Path("app/prompts")
DEFAULT_PERMISSIONS_CONFIG = Path("app/config/permissions.yaml")
DEFAULT_PROJECT_CONFIG = Path("app/config/project.yaml")
DEFAULT_RUNS_DIR = Path("runs")


@app.command()
def version() -> None:
    """Show CLI version."""

    typer.echo("local-multi-agent-company 0.1.0")


@app.command()
def run(
    request: Optional[str] = typer.Argument(
        None,
        help="Development request to process. If omitted, you will be prompted.",
    ),
    agent_config: Path = typer.Option(
        DEFAULT_AGENT_CONFIG,
        "--agent-config",
        "-c",
        help="Path to YAML or JSON agent config.",
    ),
    prompt_dir: Path = typer.Option(
        DEFAULT_PROMPT_DIR,
        "--prompt-dir",
        help="Directory containing prompt templates.",
    ),
    provider: str = typer.Option(
        "mock",
        "--provider",
        "-p",
        help="LLM provider name. Supports: mock, ollama.",
    ),
    model: str = typer.Option(
        "gpt-oss:20b",
        "--model",
        "-m",
        help="Model name used by providers that need one, such as Ollama.",
    ),
    ollama_url: str = typer.Option(
        "http://localhost:11434",
        "--ollama-url",
        help="Base URL for the local Ollama server.",
    ),
    mode: str = typer.Option(
        "sequential",
        "--mode",
        help="Workflow mode. Supported: sequential, smart.",
    ),
    runs_dir: Path = typer.Option(
        DEFAULT_RUNS_DIR,
        "--runs-dir",
        help="Directory where run logs are saved.",
    ),
) -> None:
    """Run a role-based multi-agent workflow."""

    user_request = request or typer.prompt("開発要求を入力してください")
    agent_definitions = load_agent_definitions(agent_config)
    llm_provider = create_llm_provider(
        provider_name=provider,
        model=model,
        ollama_url=ollama_url,
    )

    normalized_mode = mode.strip().lower()
    if normalized_mode == "sequential":
        workflow = SequentialWorkflow(
            agent_definitions=agent_definitions,
            prompt_dir=prompt_dir,
            llm_provider=llm_provider,
        )
    elif normalized_mode == "smart":
        workflow = SmartWorkflow(
            agent_definitions=agent_definitions,
            prompt_dir=prompt_dir,
            llm_provider=llm_provider,
        )
    else:
        raise typer.BadParameter("mode must be 'sequential' or 'smart'.")

    result = workflow.run(user_request)

    run_dir = RunStorage(runs_dir).save(result)

    typer.echo(result.final_summary)
    typer.echo(f"\nSaved run logs to: {run_dir}")


@app.command()
def chat(
    initial_message: Optional[str] = typer.Argument(
        None,
        help="First message to the CEO. If omitted, you will be prompted.",
    ),
    agent_config: Path = typer.Option(
        DEFAULT_AGENT_CONFIG,
        "--agent-config",
        "-c",
        help="Path to YAML or JSON agent config.",
    ),
    prompt_dir: Path = typer.Option(
        DEFAULT_PROMPT_DIR,
        "--prompt-dir",
        help="Directory containing prompt templates.",
    ),
    provider: str = typer.Option(
        "mock",
        "--provider",
        "-p",
        help="LLM provider name. Supports: mock, ollama.",
    ),
    model: str = typer.Option(
        "gpt-oss:20b",
        "--model",
        "-m",
        help="Model name used by providers that need one, such as Ollama.",
    ),
    ollama_url: str = typer.Option(
        "http://localhost:11434",
        "--ollama-url",
        help="Base URL for the local Ollama server.",
    ),
    runs_dir: Path = typer.Option(
        DEFAULT_RUNS_DIR,
        "--runs-dir",
        help="Directory where run logs are saved.",
    ),
) -> None:
    """Discuss the request with CEO, then run selected agents with /run."""

    agent_definitions = load_agent_definitions(agent_config)
    llm_provider = create_llm_provider(
        provider_name=provider,
        model=model,
        ollama_url=ollama_url,
    )
    session = CEOConversationSession(
        agent_definitions=agent_definitions,
        prompt_dir=prompt_dir,
        llm_provider=llm_provider,
    )

    typer.echo("CEO対話モードです。'/run' で実行、'/quit' で終了します。")

    first_message = initial_message or typer.prompt("You")
    _print_ceo_response(session.respond(first_message))

    while True:
        user_message = typer.prompt("You").strip()

        if user_message in {"/quit", "/exit"}:
            typer.echo("終了します。")
            return

        if user_message == "/run":
            workflow_request = session.build_workflow_request()
            workflow = SmartWorkflow(
                agent_definitions=agent_definitions,
                prompt_dir=prompt_dir,
                llm_provider=llm_provider,
            )
            result = workflow.run(workflow_request)
            run_dir = RunStorage(runs_dir).save(result)
            typer.echo(result.final_summary)
            typer.echo(f"\nSaved run logs to: {run_dir}")
            return

        if user_message:
            _print_ceo_response(session.respond(user_message))


@app.command()
def code(
    request: str = typer.Argument(
        ...,
        help="Coding request for the local Engineer Agent.",
    ),
    workspace: Path = typer.Option(
        Path("."),
        "--workspace",
        "-w",
        help="Workspace directory the agent may inspect and edit.",
    ),
    apply_changes: bool = typer.Option(
        False,
        "--apply",
        help="Write proposed file changes. Without this, the command is dry-run.",
    ),
    prompt_dir: Path = typer.Option(
        DEFAULT_PROMPT_DIR,
        "--prompt-dir",
        help="Directory containing prompt templates.",
    ),
    provider: str = typer.Option(
        "mock",
        "--provider",
        "-p",
        help="LLM provider name. Supports: mock, ollama.",
    ),
    model: str = typer.Option(
        "gpt-oss:20b",
        "--model",
        "-m",
        help="Model name used by providers that need one, such as Ollama.",
    ),
    ollama_url: str = typer.Option(
        "http://localhost:11434",
        "--ollama-url",
        help="Base URL for the local Ollama server.",
    ),
    max_context_files: int = typer.Option(
        20,
        "--max-context-files",
        help="Maximum number of text files to include in the prompt.",
    ),
    max_context_chars: int = typer.Option(
        24000,
        "--max-context-chars",
        help="Maximum total characters to include in coding context.",
    ),
    runs_dir: Path = typer.Option(
        DEFAULT_RUNS_DIR,
        "--runs-dir",
        help="Directory where coding logs are saved.",
    ),
) -> None:
    """Inspect a workspace and optionally apply Engineer-proposed file changes."""

    llm_provider = create_llm_provider(
        provider_name=provider,
        model=model,
        ollama_url=ollama_url,
    )
    runner = CodingAgentRunner(
        workspace=workspace,
        prompt_dir=prompt_dir,
        llm_provider=llm_provider,
    )
    result = runner.run(
        request=request,
        apply_changes=apply_changes,
        max_context_files=max_context_files,
        max_context_chars=max_context_chars,
    )
    run_dir = CodingRunStorage(runs_dir).save(result)

    typer.echo(result.to_markdown())
    typer.echo(f"\nSaved coding logs to: {run_dir}")

    if result.file_changes and not apply_changes:
        typer.echo("\nDry-run only. Re-run with --apply to write proposed files.")


@app.command()
def dev(
    initial_request: Optional[str] = typer.Argument(
        None,
        help="Initial coding request. If omitted, you can enter /code later.",
    ),
    workspace: Optional[Path] = typer.Option(
        None,
        "--workspace",
        "-w",
        help="Workspace directory the agent may inspect and edit.",
    ),
    prompt_dir: Optional[Path] = typer.Option(
        None,
        "--prompt-dir",
        help="Directory containing prompt templates.",
    ),
    provider: Optional[str] = typer.Option(
        None,
        "--provider",
        "-p",
        help="LLM provider name. Supports: mock, ollama.",
    ),
    model: Optional[str] = typer.Option(
        None,
        "--model",
        "-m",
        help="Model name used by providers that need one, such as Ollama.",
    ),
    ollama_url: Optional[str] = typer.Option(
        None,
        "--ollama-url",
        help="Base URL for the local Ollama server.",
    ),
    max_context_files: Optional[int] = typer.Option(
        None,
        "--max-context-files",
        help="Maximum number of text files to include in coding prompts.",
    ),
    max_context_chars: Optional[int] = typer.Option(
        None,
        "--max-context-chars",
        help="Maximum total characters to include in coding context.",
    ),
    runs_dir: Optional[Path] = typer.Option(
        None,
        "--runs-dir",
        help="Directory where coding logs are saved.",
    ),
    permissions: Optional[Path] = typer.Option(
        None,
        "--permissions",
        help="Path to command permissions YAML.",
    ),
    config: Path = typer.Option(
        DEFAULT_PROJECT_CONFIG,
        "--config",
        help="Path to project defaults YAML.",
    ),
) -> None:
    """Start an interactive local coding session."""

    project_config = ProjectConfig.load(config).merge(
        workspace=workspace,
        provider=provider,
        model=model,
        ollama_url=ollama_url,
        max_context_files=max_context_files,
        max_context_chars=max_context_chars,
        prompt_dir=prompt_dir,
        runs_dir=runs_dir,
        permissions=permissions,
    )
    _start_dev_session(initial_request, project_config)


@app.command()
def office(
    initial_request: Optional[str] = typer.Argument(
        None,
        help="Initial message or coding request.",
    ),
    config: Path = typer.Option(
        DEFAULT_PROJECT_CONFIG,
        "--config",
        help="Path to project defaults YAML.",
    ),
) -> None:
    """Start the company-style local coding agent with project defaults."""

    _start_dev_session(initial_request, ProjectConfig.load(config))


def _start_dev_session(
    initial_request: Optional[str],
    config: ProjectConfig,
) -> None:
    llm_provider = create_llm_provider(
        provider_name=config.provider,
        model=config.model,
        ollama_url=config.ollama_url,
    )
    session = DevSession(
        workspace=config.workspace,
        prompt_dir=config.prompt_dir,
        llm_provider=llm_provider,
        max_context_files=config.max_context_files,
        max_context_chars=config.max_context_chars,
        command_policy=CommandPolicy.load(config.permissions),
    )

    typer.echo("開発対話モードです。'/help' でコマンド、'/quit' で終了します。")
    typer.echo(
        f"workspace={config.workspace} provider={config.provider} model={config.model}"
    )
    if initial_request:
        _handle_dev_chat(session, initial_request)

    while True:
        user_input = typer.prompt("dev").strip()
        if not user_input:
            continue

        if user_input in {"/quit", "/exit"}:
            typer.echo("終了します。")
            return

        if user_input == "/help":
            _print_dev_help()
            continue

        if user_input.startswith("/code"):
            request = user_input.removeprefix("/code").strip()
            if not request:
                request = typer.prompt("coding request")
            _handle_dev_code(session, request, config.runs_dir)
            continue

        if user_input.startswith("/chat"):
            message = user_input.removeprefix("/chat").strip()
            if not message:
                message = typer.prompt("message")
            _handle_dev_chat(session, message)
            continue

        if user_input == "/apply":
            try:
                result = session.apply_last()
            except ValueError as exc:
                typer.echo(str(exc))
                continue
            run_dir = CodingRunStorage(config.runs_dir).save(result)
            typer.echo(result.to_markdown())
            typer.echo(f"\nSaved coding logs to: {run_dir}")
            continue

        if user_input.startswith("/test"):
            command = user_input.removeprefix("/test").strip() or "python3 -m pytest tests"
            result = session.run_test(command)
            _print_command_result(result)
            continue

        if user_input.startswith("/fix"):
            extra_instruction = user_input.removeprefix("/fix").strip()
            try:
                result = session.fix(extra_instruction=extra_instruction)
            except ValueError as exc:
                typer.echo(str(exc))
                continue
            run_dir = CodingRunStorage(config.runs_dir).save(result)
            typer.echo(result.to_markdown())
            typer.echo(f"\nSaved coding logs to: {run_dir}")
            if result.file_changes:
                typer.echo("\nUse /apply to write these fix changes.")
            continue

        if user_input == "/review":
            typer.echo("\nReviewer:")
            typer.echo(session.review())
            continue

        if user_input == "/qa":
            typer.echo("\nQA:")
            typer.echo(session.qa())
            continue

        if user_input.startswith("/autofix"):
            args = user_input.removeprefix("/autofix").strip().split()
            max_steps = 3
            if args and args[0].isdigit():
                max_steps = int(args.pop(0))
            command = " ".join(args) or "python3 -m pytest tests"
            logs = session.autofix(test_command=command, max_steps=max_steps)
            typer.echo("\n".join(logs))
            continue

        if user_input.startswith("/exec"):
            command = user_input.removeprefix("/exec").strip()
            if not command:
                command = typer.prompt("command")
            if _should_run_exec_command(session, command):
                result = session.run_approved_command(command)
                _print_command_result(result)
            else:
                typer.echo("Command cancelled.")
            continue

        if user_input == "/diff":
            result = session.diff()
            _print_command_result(result)
            continue

        _handle_dev_chat(session, user_input)


def _handle_dev_code(session: DevSession, request: str, runs_dir: Path) -> None:
    result = session.propose(request)
    run_dir = CodingRunStorage(runs_dir).save(result)
    typer.echo(result.to_markdown())
    typer.echo(f"\nSaved coding logs to: {run_dir}")
    if result.file_changes:
        typer.echo("\nUse /apply to write these changes, /diff to inspect git diff after applying.")


def _handle_dev_chat(session: DevSession, message: str) -> None:
    response = session.chat(message)
    typer.echo("\nAssistant:")
    typer.echo(response)


def _print_dev_help() -> None:
    typer.echo(
        "\n".join(
            [
                "Commands:",
                "  plain text       Chat about ideas, design, or next steps",
                "  /chat <message>  Same as plain text, explicitly chat",
                "  /code <request>  Create a coding proposal without writing files",
                "  /apply           Apply the last proposed file changes",
                "  /test [command]  Run an allowlisted test command",
                "  /fix [note]      Create a fix proposal using last test result and diff",
                "  /review          Review current git diff",
                "  /qa              Assess latest test result and diff",
                "  /autofix [n] [command]  Run test/fix/apply loop up to n steps",
                "  /exec <command>  Run a non-allowlisted command after explicit approval",
                "  /diff            Show git diff for the workspace",
                "  /quit            Exit",
                "",
                "Allowed test command prefixes:",
                "  configured in app/config/permissions.yaml under commands.safe",
            ]
        )
    )


def _should_run_exec_command(session: DevSession, command: str) -> bool:
    try:
        action = session.decide_command(command)
    except ValueError as exc:
        typer.echo(f"Command rejected: {exc}")
        return False

    if action == "block":
        typer.echo("Command rejected: blocked by permissions policy.")
        return False

    if action == "safe":
        typer.echo("Command policy: safe. Running without extra approval.")
        return True

    typer.echo("Command policy: ask.")
    typer.echo("It will run in the workspace after your explicit approval.")
    typer.echo(f"$ {command}")
    answer = typer.prompt("Type 'yes' to run").strip()
    return answer == "yes"


def _print_command_result(result) -> None:
    if not result.allowed:
        typer.echo(f"Command rejected: {result.error}")
        return

    typer.echo(f"$ {result.command}")
    typer.echo(f"exit code: {result.returncode}")
    if result.stdout:
        typer.echo("\nstdout:")
        typer.echo(result.stdout)
    if result.stderr:
        typer.echo("\nstderr:")
        typer.echo(result.stderr)
    if result.error:
        typer.echo(f"\nerror: {result.error}")


def _print_ceo_response(output) -> None:
    typer.echo(f"\nCEO ({output.name}):")
    typer.echo(output.content)
    typer.echo("")


if __name__ == "__main__":
    app()
