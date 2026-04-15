from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.workflow.models import WorkflowResult


class RunStorage:
    """Persist workflow runs under runs/<timestamp>/."""

    def __init__(self, runs_dir: Path) -> None:
        self.runs_dir = runs_dir

    def save(self, result: WorkflowResult) -> Path:
        run_dir = self._create_run_dir()
        self._write_json(run_dir / "run.json", result)
        self._write_markdown(run_dir / "summary.md", result)
        return run_dir

    def _create_run_dir(self) -> Path:
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(ZoneInfo("Asia/Tokyo")).strftime("%Y%m%d-%H%M%S")
        run_dir = self.runs_dir / timestamp

        suffix = 1
        while run_dir.exists():
            run_dir = self.runs_dir / f"{timestamp}-{suffix}"
            suffix += 1

        run_dir.mkdir(parents=True)
        return run_dir

    def _write_json(self, path: Path, result: WorkflowResult) -> None:
        path.write_text(
            json.dumps(result.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _write_markdown(self, path: Path, result: WorkflowResult) -> None:
        path.write_text(result.final_summary, encoding="utf-8")

