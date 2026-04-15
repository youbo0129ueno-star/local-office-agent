from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re


DEFAULT_IGNORED_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "dist",
    "build",
    "runs",
    "Library",
    "Downloads",
    "Applications",
    "Movies",
    "Music",
    "Pictures",
}

TEXT_EXTENSIONS = {
    ".py",
    ".md",
    ".txt",
    ".yaml",
    ".yml",
    ".json",
    ".toml",
    ".ini",
    ".cfg",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".html",
    ".css",
}


@dataclass(frozen=True)
class FileContext:
    """Text file included in the coding prompt."""

    path: str
    content: str
    truncated: bool = False


class WorkspaceFilesystem:
    """Safe file access constrained to one workspace root."""

    def __init__(self, root: Path) -> None:
        self.root = root.expanduser().resolve()
        if not self.root.exists():
            raise FileNotFoundError(f"Workspace does not exist: {self.root}")
        if not self.root.is_dir():
            raise NotADirectoryError(f"Workspace is not a directory: {self.root}")

    def list_files(self, max_files: int = 200) -> list[str]:
        files: list[str] = []
        stack = [self.root]

        while stack and len(files) < max_files:
            current = stack.pop()
            try:
                children = sorted(current.iterdir(), key=lambda item: item.name.lower())
            except OSError:
                continue

            for path in children:
                if len(files) >= max_files:
                    break
                if self._is_ignored(path):
                    continue
                if path.is_dir():
                    stack.append(path)
                    continue
                if path.is_file() and self._is_text_file(path):
                    files.append(self._relative(path))

        return files

    def read_context(
        self,
        request: str = "",
        max_files: int = 20,
        max_bytes_per_file: int = 8000,
        max_total_chars: int = 24000,
    ) -> list[FileContext]:
        contexts: list[FileContext] = []
        total_chars = 0
        terms = _extract_terms(request)
        for relative_path in self._prioritized_files(
            request=request,
            max_files=max_files,
        ):
            if total_chars >= max_total_chars:
                break

            path = self.resolve_safe_path(relative_path)
            raw = path.read_bytes()[:max_bytes_per_file]
            content = raw.decode("utf-8", errors="replace")
            content, truncated = _compress_content(
                content=content,
                terms=terms,
                max_chars=min(max_bytes_per_file, max_total_chars - total_chars),
            )
            if not content:
                continue

            contexts.append(
                FileContext(
                    path=relative_path,
                    content=content,
                    truncated=truncated or len(raw) >= max_bytes_per_file,
                )
            )
            total_chars += len(content)

        return contexts

    def write_file(self, relative_path: str, content: str) -> Path:
        path = self.resolve_safe_path(relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def replace_text(self, relative_path: str, find: str, replace: str) -> Path:
        path = self.resolve_safe_path(relative_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {relative_path}")

        content = path.read_text(encoding="utf-8")
        if find not in content:
            raise ValueError(f"Search text not found in {relative_path}")

        path.write_text(content.replace(find, replace, 1), encoding="utf-8")
        return path

    def resolve_safe_path(self, relative_path: str) -> Path:
        candidate = Path(relative_path)
        if candidate.is_absolute():
            raise ValueError(f"Absolute paths are not allowed: {relative_path}")

        resolved = (self.root / candidate).resolve()
        if resolved != self.root and self.root not in resolved.parents:
            raise ValueError(f"Path escapes workspace: {relative_path}")

        return resolved

    def format_context_for_prompt(self, contexts: list[FileContext]) -> str:
        if not contexts:
            return "No readable text files were selected."

        sections = []
        for item in contexts:
            sections.append(
                "\n".join(
                    [
                        f"## File: {item.path}",
                        f"truncated: {str(item.truncated).lower()}",
                        "```text",
                        item.content,
                        "```",
                    ]
                )
            )

        return "\n\n".join(sections)

    def _prioritized_files(self, request: str, max_files: int) -> list[str]:
        files = self.list_files(max_files=500)
        query_terms = _extract_terms(request)

        def score(path: str) -> tuple[int, str]:
            name = Path(path).name.lower()
            lowered = path.lower()
            query_score = -sum(1 for term in query_terms if term in lowered)
            if name in {"readme.md", "requirements.txt", "pyproject.toml", "package.json"}:
                return (query_score, 0, path)
            if path.startswith("app/"):
                return (query_score, 1, path)
            if path.startswith("tests/"):
                return (query_score, 2, path)
            if Path(path).suffix == ".py":
                return (query_score, 3, path)
            return (query_score, 4, path)

        return sorted(files, key=score)[:max_files]

    def _is_ignored(self, path: Path) -> bool:
        return any(part in DEFAULT_IGNORED_DIRS for part in path.relative_to(self.root).parts)

    def _is_text_file(self, path: Path) -> bool:
        if path.name in {"README", "Makefile"}:
            return True
        return path.suffix.lower() in TEXT_EXTENSIONS

    def _relative(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()


def _extract_terms(request: str) -> set[str]:
    return {
        term.lower()
        for term in re.findall(r"[A-Za-z0-9_./-]{3,}", request)
        if term.lower() not in {"the", "and", "for", "with"}
    }


def _compress_content(
    content: str,
    terms: set[str],
    max_chars: int,
) -> tuple[str, bool]:
    if max_chars <= 0:
        return "", True

    if len(content) <= max_chars:
        return content, False

    if not terms:
        return content[:max_chars] + "\n...[truncated]", True

    lines = content.splitlines()
    selected_indexes: set[int] = set()
    lowered_terms = {term.lower() for term in terms}

    for index, line in enumerate(lines):
        lowered_line = line.lower()
        if any(term in lowered_line for term in lowered_terms):
            for nearby in range(max(0, index - 4), min(len(lines), index + 5)):
                selected_indexes.add(nearby)

    if not selected_indexes:
        return content[:max_chars] + "\n...[truncated]", True

    snippets: list[str] = []
    last_index = -2
    for index in sorted(selected_indexes):
        if index != last_index + 1:
            snippets.append("...")
        snippets.append(lines[index])
        last_index = index

    compressed = "\n".join(snippets)
    if len(compressed) > max_chars:
        return compressed[:max_chars] + "\n...[truncated]", True

    return compressed, True
