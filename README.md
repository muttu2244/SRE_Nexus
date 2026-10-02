# SRE Nexus — Agentic Incident Triage

> On-call responders waste 40–60% of their first triage window hunting for recent
> deployments, scattered error logs, and runbooks across fragmented tools.
> SRE Nexus replaces the scavenger hunt with an agent pipeline that gathers the
> operational context and returns a **root-cause hypothesis** in seconds.

```
pager fires ──▶ orchestrator ──▶ deploy_agent   ─┐
                           ├──▶ log_agent       ─┤ deterministic tools
                           ├──▶ runbook_agent   ─┘ (deploys · logs · runbooks)
                           └──▶ synthesis_agent ──▶ LLM ──▶ root-cause hypothesis
                                                        │
                                          SSE event stream ▼
                                           React dashboard (live agent timeline)
```

## What it does

Four agents run per incident and publish findings that the synthesis agent turns into one
actionable answer:

| Agent | Tools it calls | Finding |
|---|---|---|
| `deploy_agent` | `search_deploys` | prime suspect deploy + minutes before detection + other services that shipped |
| `log_agent` | `aggregate_errors`, `search_logs` (+ LLM interpretation) | ranked error patterns, share of traffic, onset vs deploy time, sample lines |
| `runbook_agent` | `search_runbooks` | best-fit playbook with a relevance score and matched signals |
| `synthesis_agent` | LLM call | root cause, confidence, evidence, blast radius, remediation commands, runbook |

Every step (tool call, finding, hypothesis) is streamed to the UI as it happens, so a
responder sees the investigation as a live timeline instead of a wall of JSON.

## Quick start

```bash
# 1. backend
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt   # Windows
# .venv/bin/pip install -r backend/requirements.txt              # macOS/Linux
cd backend && ../.venv/Scripts/python -m uvicorn app.main:app --port 8000

# 2. frontend (optional — the backend also serves frontend/dist if it exists)
cd frontend && npm install && npm run dev       # http://localhost:5173
```

Then open the app, pick an incident from the left rail, and press **run triage**.
A hypothesis lands in ~6 seconds of demo pacing.

> This checkout has no system Node, so a portable Node 22 lives in `.tooling/`:
> `export PATH="$PWD/.tooling/node-v22.14.0-win-x64:$PATH"` before running npm.

### Live LLM mode

Without a key the pipeline runs fully offline in `mock` mode (deterministic reasoning,
same output shape). Point it at any OpenAI-compatible endpoint to use a real model:

```bash
export LLM_API_KEY=sk-...           # or OPENAI_API_KEY
export LLM_BASE_URL=https://api.openai.com/v1
export LLM_MODEL=gpt-4o-mini
```

Live-mode failures (network, bad JSON) degrade gracefully to the mock path, and the
answer key stored in the scenario is never sent to a model.

| Env var | Default | Purpose |
|---|---|---|
| `LLM_API_KEY` / `OPENAI_API_KEY` | – | presence switches the app from mock to live |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | any OpenAI-compatible base URL |
| `LLM_MODEL` | `gpt-4o-mini` | model id |
| `SIM_DELAY` | `0.25` | seconds between agent steps (demo pacing; `0` for tests) |
| `CORS_ORIGINS` | `http://localhost:5173,...` | only needed when the UI is hosted separately |
| `PORT` | `8000` | injected by Render / Railway / Fly |

## Deploy

The app ships as **one container** that serves both the API and the built dashboard on a
single port, which keeps the SSE stream simple. A public demo should run in **mock mode**
(no `LLM_API_KEY`): it costs nothing and nobody can drain your API credits through the URL.

### Render (free subdomain, one click)

Push this repo to GitHub, then use the [render.yaml](render.yaml) blueprint
(*New → Blueprint*). You get `https://<service-name>.onrender.com`, free tier, with
`/api/health` wired as the health check. Note the free plan sleeps after 15 min idle.

### Railway / Fly.io / any Docker host

```bash
docker build -t sre-nexus .
docker run -p 8000:8000 sre-nexus          # http://localhost:8000
```

[Procfile](Procfile) is included for Railway-style platforms that read it directly.

### Your own domain

Point a domain at the host with free Cloudflare DNS, then add it to `CORS_ORIGINS`
(comma-separated; `*` is allowed and disables credentialed cookies). A `.com` costs
about $10/yr at Cloudflare Registrar — `.ai` is $70–140/yr, and `.dev` ~$12–15/yr.

```bash
docker run -e CORS_ORIGINS="https://demo.yourdomain.com" -p 8000:8000 sre-nexus
```

> Runs are held in process memory ([orchestrator.py](backend/app/orchestrator.py)), so the
> container is single-instance. Scale-out needs shared run state (Redis/Postgres) and
> sticky SSE connections.

## Project layout

```
Dockerfile             multi-stage: Node builds the UI, slim Python serves API + UI
render.yaml / Procfile deploy configs
backend/app/
  main.py             FastAPI routes + SSE stream (+ serves the built dashboard)
  orchestrator.py     runs the agents, records every event
  agents/             base context + deploy / log / runbook / synthesis agents
  tools.py            deterministic data tools (swap here for real integrations)
  datastore.py        simulated incidents: deploys, logs, runbooks + answer keys
  llm.py              OpenAI-compatible client, JSON extraction, mock reasoning
  models.py           dataclasses + run/event bookkeeping
backend/tests/        15 tests: tools, full pipeline, HTTP API, SSE transcript
frontend/src/         React dashboard (timeline, findings, hypothesis card)
```

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | status, llm mode, agent list |
| `GET` | `/api/scenarios` | incident catalog |
| `GET` | `/api/scenarios/{id}` | full incident detail (deploys/logs/runbooks, no answer key) |
| `POST` | `/api/triage` | `{ "scenario_id": "..." }` → starts a run, returns `run_id` |
| `GET` | `/api/triage/{run_id}` | run snapshot (events + hypothesis) |
| `GET` | `/api/triage/{run_id}/stream` | SSE: replays then live-streams every agent event |

Event types: `run_started`, `agent_started`, `tool_call`, `tool_result`, `finding`,
`agent_completed`, `hypothesis`, `run_completed`, `error`.

## Tests

```bash
cd backend && ../.venv/Scripts/python -m pytest tests -q      # 15 passed
cd frontend && npx tsc --noEmit                              # typecheck
```

The pipeline tests assert the real contract: each scenario's agents must surface the
right suspect deploy, the right error pattern, the right runbook, and a hypothesis whose
confidence, evidence, and remediation steps match the stored answer key.

## Going to production

The agents never touch the datastore directly — they call the functions in
[tools.py](backend/app/tools.py). Replace `search_deploys` with GitHub Deployments /
Argo CD, `aggregate_errors` with Datadog or Loki, and `search_runbooks` with a wiki API,
and the rest of the system is unchanged. Scenario ground truth exists only for tests and
mock mode.