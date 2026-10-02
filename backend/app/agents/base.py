"""Agent package: base execution context shared by all triage agents."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Callable

from ..config import settings
from ..llm import LLMClient
from ..models import Run, Scenario

log = logging.getLogger("sre_nexus.agents")


class AgentContext:
    """Everything an agent needs: the scenario data, an event sink, and pacing."""

    def __init__(self, run: Run, scenario: Scenario, llm: LLMClient):
        self.run = run
        self.scenario = scenario
        self.llm = llm
        self.findings: dict[str, dict] = {}

    # -- event plumbing ---------------------------------------------------- #

    async def pace(self) -> None:
        if settings.sim_delay > 0:
            await asyncio.sleep(settings.sim_delay)

    def emit(self, type: str, agent: str | None, message: str, data: dict | None = None) -> None:
        self.run.add_event(type=type, agent=agent, message=message, data=data)

    async def start(self, agent: str, description: str) -> None:
        self.emit("agent_started", agent, description)
        await self.pace()

    async def tool(
        self,
        agent: str,
        tool: str,
        args: dict,
        fn: Callable[[], Any],
        summary: Callable[[Any], str],
    ) -> Any:
        """Emit tool_call -> run the deterministic tool -> emit tool_result."""
        self.emit(
            "tool_call",
            agent,
            f"{tool}({json.dumps(args, separators=(',', ':'))})",
            {"tool": tool, "args": args},
        )
        await self.pace()
        result = fn()
        self.emit("tool_result", agent, summary(result), {"tool": tool, "result": result})
        await self.pace()
        return result

    async def finding(self, agent: str, key: str, title: str, payload: dict) -> None:
        self.findings[key] = payload
        self.emit("finding", agent, title, {"key": key, "title": title, "payload": payload})
        await self.pace()

    async def done(self, agent: str, message: str) -> None:
        self.emit("agent_completed", agent, message)
        await self.pace()
