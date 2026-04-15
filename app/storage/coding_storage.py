from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.workflow.coding_runner import CodingResult


class CodingRunStorage:
    """Persist coding-agent runs under runs/<timestamp>/."""

    def __init__(self, runs_dir: Path) -> None:
        self.runs_dir = runs_dir

    def save(self, result: CodingResult) -> Path:
        run_dir = self._create_run_dir()
        (run_dir / "coding.json").write_text(
            json.dumps(result.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (run_dir / "coding.md").write_text(result.to_markdown(), encoding="utf-8")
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

