from __future__ import annotations

import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.tools.permissions import CommandPolicy, PermissionAction

SHELL_META_CHARS = {"|", "&", ";", "<", ">", "`", "$"}


@dataclass(frozen=True)
class CommandResult:
    """Result of a local command execution."""

    command: str
    returncode: int
    stdout: str
    stderr: str
    allowed: bool
    error: str = ""


class LocalShell:
    """Small allowlisted shell runner constrained to one workspace."""

    def __init__(
        self,
        workspace: Path,
        timeout_seconds: int = 120,
        policy: CommandPolicy | None = None,
    ) -> None:
        self.workspace = workspace.expanduser().resolve()
        self.timeout_seconds = timeout_seconds
        self.policy = policy or CommandPolicy.default()
        if not self.workspace.exists():
            raise FileNotFoundError(f"Workspace does not exist: {self.workspace}")
        if not self.workspace.is_dir():
            raise NotADirectoryError(f"Workspace is not a directory: {self.workspace}")

    def run_allowed(self, command: str) -> CommandResult:
        try:
            args = self._parse_command(command)
        except ValueError as exc:
            return CommandResult(command, 1, "", "", False, str(exc))

        action = self.policy.decide(args)
        if action != "safe":
            return CommandResult(
                command=command,
                returncode=1,
                stdout="",
                stderr="",
                allowed=False,
                error=f"Command policy is '{action}', not 'safe'.",
            )

        return self._run_args(command, args)

    def run_approved(self, command: str) -> CommandResult:
        try:
            args = self._parse_command(command)
        except ValueError as exc:
            return CommandResult(command, 1, "", "", False, str(exc))

        action = self.policy.decide(args)
        if action == "block":
            return CommandResult(
                command=command,
                returncode=1,
                stdout="",
                stderr="",
                allowed=False,
                error="Command is blocked by policy.",
            )

        return self._run_args(command, args)

    def decide(self, command: str) -> PermissionAction:
        args = self._parse_command(command)
        return self.policy.decide(args)

    def _run_args(self, command: str, args: list[str]) -> CommandResult:
        try:
            completed = subprocess.run(
                args,
                cwd=self.workspace,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return CommandResult(command, 1, "", "", True, str(exc))

        return CommandResult(
            command=command,
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
            allowed=True,
        )

    def git_diff(self) -> CommandResult:
        repo_check = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=self.workspace,
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
            check=False,
        )
        if repo_check.returncode != 0:
            return CommandResult(
                command="git diff --",
                returncode=1,
                stdout="",
                stderr="",
                allowed=True,
                error="Workspace is not inside a git repository.",
            )

        try:
            completed = subprocess.run(
                ["git", "diff", "--"],
                cwd=self.workspace,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return CommandResult("git diff --", 1, "", "", True, str(exc))

        return CommandResult(
            command="git diff --",
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
            allowed=True,
        )

    def _parse_command(self, command: str) -> list[str]:
        if any(char in command for char in SHELL_META_CHARS):
            raise ValueError("Shell metacharacters are not allowed.")

        args = shlex.split(command)
        if not args:
            raise ValueError("Command must not be empty.")

        return args
