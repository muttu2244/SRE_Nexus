"""Environment-driven configuration for the SRE Nexus backend."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _first(*names: str) -> str | None:
    for n in names:
        val = os.getenv(n)
        if val:
            return val
    return None


@dataclass(frozen=True)
class Settings:
    llm_base_url: str = field(default_factory=lambda: os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"))
    llm_api_key: str | None = field(default_factory=lambda: _first("LLM_API_KEY", "OPENAI_API_KEY"))
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "gpt-4o-mini"))
    llm_timeout: float = field(default_factory=lambda: float(os.getenv("LLM_TIMEOUT", "45")))
    # Seconds the orchestrator pauses between agent steps so the timeline is readable in the UI.
    sim_delay: float = field(default_factory=lambda: float(os.getenv("SIM_DELAY", "0.25")))

    @property
    def llm_mode(self) -> str:
        return "live" if self.llm_api_key else "mock"


settings = Settings()
