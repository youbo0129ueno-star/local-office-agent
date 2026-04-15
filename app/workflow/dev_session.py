from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from app.llm.base import LLMProvider
from app.tools.permissions import CommandPolicy, PermissionAction
from app.tools.shell import CommandResult, LocalShell
from app.workflow.coding_runner import CodingAgentRunner, CodingResult


class DevSession:
    """Interactive local development session for CLI use."""

    def __init__(
        self,
        workspace: Path,
        prompt_dir: Path,
        llm_provider: LLMProvider,
        max_context_files: int = 20,
        max_context_chars: int = 24000,
        command_policy: CommandPolicy | None = None,
    ) -> None:
        self.runner = CodingAgentRunner(
            workspace=workspace,
            prompt_dir=prompt_dir,
            llm_provider=llm_provider,
        )
        self.shell = LocalShell(workspace=workspace, policy=command_policy)
        self.max_context_files = max_context_files
        self.max_context_chars = max_context_chars
        self.prompt_dir = prompt_dir
        self.llm_provider = llm_provider
        self.last_request: str | None = None
        self.last_result: CodingResult | None = None
        self.last_test_result: CommandResult | None = None
        self.chat_messages: list[tuple[str, str]] = []

    def chat(self, message: str) -> str:
        if not message.strip():
            raise ValueError("Message must not be empty.")

        self.chat_messages.append(("user", message))
        prompt = self._build_chat_prompt(message)
        response = self.llm_provider.generate(
            role="DevAssistant",
            system_prompt=prompt,
            user_input=message,
        )
        self.chat_messages.append(("assistant", response))
        return response

    def propose(self, request: str) -> CodingResult:
        result = self.runner.run(
            request=request,
            apply_changes=False,
            max_context_files=self.max_context_files,
            max_context_chars=self.max_context_chars,
        )
        self.last_request = request
        self.last_result = result
        return result

    def apply_last(self) -> CodingResult:
        if self.last_result is None:
            raise ValueError("No coding proposal exists. Run /code first.")

        applied_paths: list[str] = []
        errors = list(self.last_result.errors)
        for change in self.last_result.file_changes:
            try:
                path = self.runner.filesystem.write_file(change.path, change.content)
                applied_paths.append(
                    path.relative_to(self.runner.filesystem.root).as_posix()
                )
            except (OSError, ValueError) as exc:
                errors.append(f"{change.path}: {exc}")

        self.last_result = replace(
            self.last_result,
            applied=bool(applied_paths) and not errors,
            applied_paths=applied_paths,
            errors=errors,
        )
        return self.last_result

    def run_test(self, command: str) -> CommandResult:
        result = self.shell.run_allowed(command)
        self.last_test_result = result
        return result

    def run_approved_command(self, command: str) -> CommandResult:
        return self.shell.run_approved(command)

    def decide_command(self, command: str) -> PermissionAction:
        return self.shell.decide(command)

    def diff(self) -> CommandResult:
        return self.shell.git_diff()

    def review(self) -> str:
        diff = self.diff()
        prompt = self._build_prompt(
            template_name="diff_review.md",
            request=self.last_request or "明示的な依頼なし",
            diff=diff.stdout or diff.error or "(no diff)",
            test_result=self._format_test_context(),
        )
        return self.llm_provider.generate(
            role="Reviewer",
            system_prompt=prompt,
            user_input=self.last_request or "diff review",
        )

    def qa(self) -> str:
        diff = self.diff()
        prompt = self._build_prompt(
            template_name="qa_result.md",
            request=self.last_request or "明示的な依頼なし",
            diff=diff.stdout or diff.error or "(no diff)",
            test_result=self._format_test_context(),
        )
        return self.llm_provider.generate(
            role="QA",
            system_prompt=prompt,
            user_input=self.last_request or "qa",
        )

    def autofix(
        self,
        test_command: str = "python3 -m pytest tests",
        max_steps: int = 3,
    ) -> list[str]:
        logs: list[str] = []
        for step in range(1, max_steps + 1):
            test_result = self.run_test(test_command)
            logs.append(f"step {step}: test exit code {test_result.returncode}")
            if test_result.returncode == 0:
                logs.append("tests passed; autofix stopped")
                break

            fix_result = self.fix(extra_instruction=f"autofix step {step}")
            logs.append(f"step {step}: proposed {len(fix_result.edits)} edits and {len(fix_result.file_changes)} file writes")
            applied = self.apply_last()
            logs.append(f"step {step}: applied={applied.applied}, errors={len(applied.errors)}")
            if applied.errors:
                break

        return logs

    def fix(self, extra_instruction: str = "") -> CodingResult:
        if self.last_request is None:
            raise ValueError("No previous coding request exists. Run /code first.")

        test_context = self._format_test_context()
        diff_context = self._format_diff_context()
        request = "\n".join(
            [
                "直前の開発依頼を、テスト結果と差分を踏まえて修正してください。",
                "",
                "# Original Request",
                self.last_request,
                "",
                "# Latest Test Result",
                test_context,
                "",
                "# Current Diff",
                diff_context,
                "",
                "# Extra Instruction",
                extra_instruction or "なし",
            ]
        )
        return self.propose(request)

    def _format_test_context(self) -> str:
        if self.last_test_result is None:
            return "まだテストは実行されていません。"

        return "\n".join(
            [
                f"command: {self.last_test_result.command}",
                f"exit_code: {self.last_test_result.returncode}",
                "stdout:",
                self.last_test_result.stdout[-4000:] or "(empty)",
                "stderr:",
                self.last_test_result.stderr[-4000:] or "(empty)",
                "error:",
                self.last_test_result.error or "(none)",
            ]
        )

    def _format_diff_context(self) -> str:
        diff = self.diff()
        if diff.error:
            return diff.error
        return diff.stdout[-6000:] or "(no diff)"

    def _build_prompt(
        self,
        template_name: str,
        request: str,
        diff: str,
        test_result: str,
    ) -> str:
        template_path = self.prompt_dir / template_name
        if not template_path.exists():
            raise FileNotFoundError(f"Prompt template not found: {template_path}")

        return template_path.read_text(encoding="utf-8").format(
            request=request,
            diff=diff[-8000:],
            test_result=test_result[-6000:],
        )

    def _build_chat_prompt(self, message: str) -> str:
        template_path = self.prompt_dir / "dev_chat.md"
        if not template_path.exists():
            raise FileNotFoundError(f"Prompt template not found: {template_path}")

        context_lines = []
        if self.last_request:
            context_lines.append(f"last_request: {self.last_request}")
        if self.last_result:
            context_lines.append(f"last_coding_summary: {self.last_result.summary}")
        if self.last_test_result:
            context_lines.append(
                f"last_test: {self.last_test_result.command} -> {self.last_test_result.returncode}"
            )
        if self.chat_messages:
            recent = self.chat_messages[-6:]
            context_lines.append("recent_chat:")
            context_lines.extend(f"{speaker}: {content}" for speaker, content in recent)

        session_context = "\n".join(context_lines) or "No previous context."

        return template_path.read_text(encoding="utf-8").format(
            message=message,
            session_context=session_context,
        )
