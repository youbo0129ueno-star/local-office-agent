from __future__ import annotations

from abc import ABC, abstractmethod


class LLMProvider(ABC):
    """Provider interface for all LLM backends."""

    @abstractmethod
    def generate(self, role: str, system_prompt: str, user_input: str) -> str:
        """Generate a response for one agent."""

