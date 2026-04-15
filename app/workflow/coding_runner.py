from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.llm.base import LLMProvider
from app.tools.filesystem import WorkspaceFilesystem


@dataclass(frozen=True)
class FileChange:
    """One file change proposed by the coding agent."""

    path: str
    content: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        return {
            "path": self.path,
            "content": self.content,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class SearchReplaceEdit:
    """One local search/replace edit."""

    path: str
    find: str
    replace: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        return {
            "path": self.path,
            "find": self.find,
            "replace": self.replace,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class CodingResult:
    """Result of one local coding-agent run."""

    request: str
    workspace: str
    summary: str
    raw_response: str
    file_changes: list[FileChange]
    edits: list[SearchReplaceEdit]
    applied: bool
    applied_paths: list[str]
    errors: list[str]

    def to_dict(self) -> dict[str, object]:
        return {
            "request": self.request,
            "workspace": self.workspace,
            "summary": self.summary,
            "raw_response": self.raw_response,
            "file_changes": [change.to_dict() for change in self.file_changes],
            "edits": [edit.to_dict() for edit in self.edits],
            "applied": self.applied,
            "applied_paths": self.applied_paths,
            "errors": self.errors,
        }

    def to_markdown(self) -> str:
        sections = [
            "# Coding Agent Result",
            "",
            "## Request",
            self.request,
            "",
            "## Workspace",
            self.workspace,
            "",
            "## Summary",
            self.summary,
            "",
            "## Proposed Search/Replace Edits",
        ]

        if not self.edits:
            sections.append("No search/replace edits proposed.")
        else:
            for edit in self.edits:
                sections.extend(
                    [
                        "",
                        f"### {edit.path}",
                        "",
                        f"Reason: {edit.reason}",
                        "",
                        "Find:",
                        "```text",
                        edit.find,
                        "```",
                        "",
                        "Replace:",
                        "```text",
                        edit.replace,
                        "```",
                    ]
                )

        sections.extend(["", "## Proposed File Writes"])

        if not self.file_changes:
            sections.append("No file changes proposed.")
        else:
            for change in self.file_changes:
                sections.extend(
                    [
                        "",
                        f"### {change.path}",
                        "",
                        f"Reason: {change.reason}",
                        "",
                        "```text",
                        change.content,
                        "```",
                    ]
                )

        sections.extend(["", "## Applied", str(self.applied)])

        if self.applied_paths:
            sections.extend(["", "## Applied Paths"])
            sections.extend(f"- {path}" for path in self.applied_paths)

        if self.errors:
            sections.extend(["", "## Errors"])
            sections.extend(f"- {error}" for error in self.errors)

        return "\n".join(sections)


class CodingAgentRunner:
    """Engineer-like local agent that can inspect files and optionally write them."""

    def __init__(
        self,
        workspace: Path,
        prompt_dir: Path,
        llm_provider: LLMProvider,
    ) -> None:
        self.filesystem = WorkspaceFilesystem(workspace)
        self.prompt_dir = prompt_dir
        self.llm_provider = llm_provider

    def run(
        self,
        request: str,
        apply_changes: bool = False,
        max_context_files: int = 20,
        max_context_chars: int = 24000,
    ) -> CodingResult:
        if not request.strip():
            raise ValueError("Request must not be empty.")

        contexts = self.filesystem.read_context(
            request=request,
            max_files=max_context_files,
            max_total_chars=max_context_chars,
        )
        system_prompt = self._build_prompt(
            request=request,
            workspace_context=self.filesystem.format_context_for_prompt(contexts),
        )
        raw_response = self.llm_provider.generate(
            role="Engineer",
            system_prompt=system_prompt,
            user_input=request,
        )
        summary, file_changes, edits, errors = parse_coding_response(raw_response)

        applied_paths: list[str] = []
        if apply_changes:
            for edit in edits:
                try:
                    path = self.filesystem.replace_text(
                        edit.path,
                        edit.find,
                        edit.replace,
                    )
                    applied_paths.append(path.relative_to(self.filesystem.root).as_posix())
                except (OSError, ValueError) as exc:
                    errors.append(f"{edit.path}: {exc}")
            for change in file_changes:
                try:
                    path = self.filesystem.write_file(change.path, change.content)
                    applied_paths.append(path.relative_to(self.filesystem.root).as_posix())
                except (OSError, ValueError) as exc:
                    errors.append(f"{change.path}: {exc}")

        return CodingResult(
            request=request,
            workspace=str(self.filesystem.root),
            summary=summary,
            raw_response=raw_response,
            file_changes=file_changes,
            edits=edits,
            applied=bool(applied_paths) and not errors,
            applied_paths=applied_paths,
            errors=errors,
        )

    def _build_prompt(self, request: str, workspace_context: str) -> str:
        template_path = self.prompt_dir / "engineer_coding.md"
        if not template_path.exists():
            raise FileNotFoundError(f"Prompt template not found: {template_path}")

        return template_path.read_text(encoding="utf-8").format(
            request=request,
            workspace_root=self.filesystem.root,
            workspace_context=workspace_context,
        )


def parse_coding_response(
    raw_response: str,
) -> tuple[str, list[FileChange], list[SearchReplaceEdit], list[str]]:
    data = _load_json_object(raw_response)
    if not data:
        return raw_response.strip(), [], [], ["LLM did not return valid JSON."]

    summary = str(data.get("summary", "")).strip() or "No summary provided."
    edits, edit_errors = _parse_edits(data.get("edits", []))
    raw_changes = data.get("file_changes", [])
    if not isinstance(raw_changes, list):
        return summary, [], edits, edit_errors + ["'file_changes' must be a list."]

    changes: list[FileChange] = []
    errors: list[str] = list(edit_errors)
    for index, item in enumerate(raw_changes):
        if not isinstance(item, dict):
            errors.append(f"file_changes[{index}] is not an object.")
            continue

        path = str(item.get("path", "")).strip()
        content = item.get("content")
        reason = str(item.get("reason", "")).strip()
        if not path or not isinstance(content, str):
            errors.append(f"file_changes[{index}] requires path and string content.")
            continue

        changes.append(
            FileChange(
                path=path,
                content=content,
                reason=reason or "No reason provided.",
            )
        )

    return summary, changes, edits, errors


def _parse_edits(value: Any) -> tuple[list[SearchReplaceEdit], list[str]]:
    if not isinstance(value, list):
        return [], ["'edits' must be a list."]

    edits: list[SearchReplaceEdit] = []
    errors: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            errors.append(f"edits[{index}] is not an object.")
            continue

        path = str(item.get("path", "")).strip()
        find = item.get("find")
        replace = item.get("replace")
        reason = str(item.get("reason", "")).strip()
        if not path or not isinstance(find, str) or not isinstance(replace, str):
            errors.append(f"edits[{index}] requires path, find, and replace.")
            continue

        edits.append(
            SearchReplaceEdit(
                path=path,
                find=find,
                replace=replace,
                reason=reason or "No reason provided.",
            )
        )

    return edits, errors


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
