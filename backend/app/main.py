"""SRE Nexus — FastAPI app: scenario catalog, triage runs, SSE event stream."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import orchestrator
from .agents import deploy_agent, log_agent, runbook_agent, synthesis_agent
from .config import settings
from .datastore import SCENARIOS, get_scenario
from .llm import llm

app = FastAPI(title="SRE Nexus", version="0.1.0", description="Agentic incident triage")

# Single-origin deployments (the container serves the UI and API together) need no CORS;
# set CORS_ORIGINS only when the dashboard is hosted separately.
CORS_ORIGINS = [
    o
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in CORS_ORIGINS if o.strip()],
    allow_credentials="*" not in CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

AGENTS = [deploy_agent.AGENT, log_agent.AGENT, runbook_agent.AGENT, synthesis_agent.AGENT]


class TriageRequest(BaseModel):
    scenario_id: str


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "llm_mode": llm.mode,
        "model": settings.llm_model if llm.mode == "live" else "deterministic-mock",
        "agents": AGENTS,
        "scenarios": len(SCENARIOS),
    }


@app.get("/api/scenarios")
def list_scenarios() -> list[dict]:
    return [s.summary_dict() for s in SCENARIOS.values()]


@app.get("/api/scenarios/{scenario_id}")
def scenario_detail(scenario_id: str) -> dict:
    sc = get_scenario(scenario_id)
    if not sc:
        raise HTTPException(404, f"unknown scenario '{scenario_id}'")
    return sc.public_dict()


@app.post("/api/triage")
async def start_triage(req: TriageRequest) -> dict:
    sc = get_scenario(req.scenario_id)
    if not sc:
        raise HTTPException(404, f"unknown scenario '{req.scenario_id}'")
    run = orchestrator.create_run(sc.id)
    orchestrator.start_run(run, sc)
    return {"run_id": run.id, "scenario_id": sc.id, "status": run.status}


@app.get("/api/triage/{run_id}")
def triage_snapshot(run_id: str) -> dict:
    run = orchestrator.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    return run.snapshot()


@app.get("/api/triage/{run_id}/stream")
async def triage_stream(run_id: str) -> StreamingResponse:
    run = orchestrator.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")

    async def event_gen():
        idx = 0
        while True:
            # Events are appended by a task on this same loop, so plain indexing is safe.
            while idx < len(run.events):
                ev = run.events[idx]
                idx += 1
                payload = json.dumps(ev.to_dict())
                yield f"id: {ev.id}\nevent: {ev.type}\ndata: {payload}\n\n"
            if run.status in ("completed", "failed") and idx >= len(run.events):
                break
            await asyncio.sleep(0.05)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


# Serve the built dashboard when frontend/dist exists (single-process demo mode).
_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
