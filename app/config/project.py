from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class ProjectConfig:
    """User defaults for short CLI startup."""

    workspace: Path = Path(".")
    provider: str = "mock"
    model: str = "gpt-oss:20b"
    ollama_url: str = "http://localhost:11434"
    max_context_files: int = 20
    max_context_chars: int = 24000
    prompt_dir: Path = Path("app/prompts")
    runs_dir: Path = Path("runs")
    permissions: Path = Path("app/config/permissions.yaml")

    @classmethod
    def load(cls, path: Path) -> "ProjectConfig":
        if not path.exists():
            return cls()

        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict):
            raise ValueError("Project config root must be an object.")

        return cls(
            workspace=Path(str(data.get("workspace", cls.workspace))),
            provider=str(data.get("provider", cls.provider)),
            model=str(data.get("model", cls.model)),
            ollama_url=str(data.get("ollama_url", cls.ollama_url)),
            max_context_files=int(data.get("max_context_files", cls.max_context_files)),
            max_context_chars=int(data.get("max_context_chars", cls.max_context_chars)),
            prompt_dir=Path(str(data.get("prompt_dir", cls.prompt_dir))),
            runs_dir=Path(str(data.get("runs_dir", cls.runs_dir))),
            permissions=Path(str(data.get("permissions", cls.permissions))),
        )

    def merge(
        self,
        workspace: Path | None = None,
        provider: str | None = None,
        model: str | None = None,
        ollama_url: str | None = None,
        max_context_files: int | None = None,
        max_context_chars: int | None = None,
        prompt_dir: Path | None = None,
        runs_dir: Path | None = None,
        permissions: Path | None = None,
    ) -> "ProjectConfig":
        return ProjectConfig(
            workspace=workspace or self.workspace,
            provider=provider or self.provider,
            model=model or self.model,
            ollama_url=ollama_url or self.ollama_url,
            max_context_files=max_context_files or self.max_context_files,
            max_context_chars=max_context_chars or self.max_context_chars,
            prompt_dir=prompt_dir or self.prompt_dir,
            runs_dir=runs_dir or self.runs_dir,
            permissions=permissions or self.permissions,
        )

