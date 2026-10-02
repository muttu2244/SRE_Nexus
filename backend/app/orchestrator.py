"""Orchestrator: runs the four agents sequentially and records every event."""

from __future__ import annotations

import asyncio
import logging
from time import monotonic

from .agents import deploy_agent, log_agent, runbook_agent, synthesis_agent
from .agents.base import AgentContext
from .config import settings
from .llm import llm
from .models import Run, Scenario

log = logging.getLogger("sre_nexus.orchestrator")

RUNS: dict[str, Run] = {}


def create_run(scenario_id: str) -> Run:
    run = Run.new(scenario_id)
    RUNS[run.id] = run
    return run


def get_run(run_id: str) -> Run | None:
    return RUNS.get(run_id)


def start_run(run: Run, scenario: Scenario) -> None:
    """Kick off triage as a background task; events stream via /stream."""
    run.status = "running"
    run.task = asyncio.create_task(execute(run, scenario))


async def execute(run: Run, scenario: Scenario) -> None:
    ctx = AgentContext(run, scenario, llm)
    started = monotonic()
    run.add_event(
        "run_started",
        "orchestrator",
        f"Triage started for {scenario.title} ({scenario.severity})",
        {
            "run_id": run.id,
            "scenario_id": scenario.id,
            "severity": scenario.severity,
            "services": scenario.services,
            "llm_mode": llm.mode,
            "agents": ["deploy_agent", "log_agent", "runbook_agent", "synthesis_agent"],
        },
    )
    await ctx.pace()
    try:
        await deploy_agent.run(ctx)
        await log_agent.run(ctx)
        await runbook_agent.run(ctx)
        hypothesis = await synthesis_agent.run(ctx)
        run.hypothesis = hypothesis
        elapsed = monotonic() - started
        run.status = "completed"
        run.add_event(
            "run_completed",
            "orchestrator",
            f"Triage complete — root cause identified in {elapsed:.1f}s "
            f"(confidence {float(hypothesis.get('confidence', 0)):.0%})",
            {
                "elapsed_s": round(elapsed, 2),
                "confidence": hypothesis.get("confidence"),
                "event_count": len(run.events),
            },
        )
    except Exception as exc:  # pragma: no cover - defensive
        log.exception("triage run %s failed", run.id)
        run.status = "failed"
        run.add_event("error", "orchestrator", f"Triage failed: {exc}", {"error": str(exc)})
