from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.llm.base import LLMProvider


class OllamaProvider(LLMProvider):
    """LLM provider backed by a local Ollama server."""

    def __init__(
        self,
        model: str = "gpt-oss:20b",
        base_url: str = "http://localhost:11434",
        timeout_seconds: int = 300,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def generate(self, role: str, system_prompt: str, user_input: str) -> str:
        payload = {
            "model": self.model,
            "system": system_prompt,
            "prompt": self._build_user_prompt(role, user_input),
            "stream": False,
        }

        request = Request(
            url=f"{self.base_url}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                response_body = response.read().decode("utf-8")
        except HTTPError as exc:
            error_body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Ollama request failed with HTTP {exc.code}: {error_body}"
            ) from exc
        except URLError as exc:
            raise RuntimeError(
                "Could not connect to Ollama. Start it with 'ollama serve' "
                f"or check --ollama-url. Details: {exc.reason}"
            ) from exc

        data = json.loads(response_body)
        generated_text = data.get("response")

        if not isinstance(generated_text, str):
            raise RuntimeError(f"Unexpected Ollama response: {response_body}")

        return generated_text.strip()

    def _build_user_prompt(self, role: str, user_input: str) -> str:
        return "\n".join(
            [
                f"あなたは {role} エージェントです。",
                "日本語で、実務で次の担当者に渡せる具体度で回答してください。",
                "",
                "# 開発要求",
                user_input,
            ]
        )

