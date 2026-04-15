from __future__ import annotations

from app.llm.base import LLMProvider
from app.llm.mock import MockLLMProvider
from app.llm.ollama import OllamaProvider


def create_llm_provider(
    provider_name: str,
    model: str = "gpt-oss:20b",
    ollama_url: str = "http://localhost:11434",
) -> LLMProvider:
    """Create an LLM provider by name."""

    normalized = provider_name.strip().lower()

    if normalized == "mock":
        return MockLLMProvider()

    if normalized == "ollama":
        return OllamaProvider(model=model, base_url=ollama_url)

    raise ValueError(
        f"Unsupported LLM provider: {provider_name}. "
        "Supported providers: mock, ollama."
    )
