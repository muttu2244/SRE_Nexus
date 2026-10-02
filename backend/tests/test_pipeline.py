"""Tests for the SRE Nexus triage pipeline."""

from __future__ import annotations

import os
import time

os.environ.setdefault("SIM_DELAY", "0")  # must be set before app.config is imported

import pytest
from fastapi.testclient import TestClient

from app import orchestrator, tools
from app.datastore import SCENARIOS
from app.llm import llm, _extract_json, build_evidence
from app.main import app


# --------------------------------------------------------------------------- #
# Data integrity
# --------------------------------------------------------------------------- #

def test_scenario_catalog_is_complete():
    assert set(SCENARIOS) == {"payments-502", "search-oom", "checkout-db-pool"}
    for sc in SCENARIOS.values():
        assert sc.deploys, f"{sc.id}: no deploys"
        assert sc.logs, f"{sc.id}: no logs"
        assert sc.runbooks, f"{sc.id}: no runbooks"
        assert sc.ground_truth.runbook_id in {rb.id for rb in sc.runbooks}
        assert sc.services
        assert sc.severity.startswith("SEV-")


def test_ground_truth_is_not_leaked_by_api_payload():
    for sc in SCENARIOS.values():
        assert "ground_truth" not in sc.public_dict()
        assert "ground_truth" not in sc.summary_dict()


# --------------------------------------------------------------------------- #
# Tools
# --------------------------------------------------------------------------- #

def test_aggregate_errors_ranks_dominant_signature():
    sc = SCENARIOS["payments-502"]
    result = tools.aggregate_errors(sc, since=None, top=4)
    top = result["signatures"][0]
    assert top["signature"] == "payments.invalid_header"
    assert top["share"] > 40
    assert top["count"] > 500
    assert result["total_errors"] == sum(
        1 for e in sc.logs if e.level in ("ERROR", "WARN")
    )


def test_search_deploys_respects_service_and_window():
    from datetime import timedelta

    from app.models import iso

    sc = SCENARIOS["payments-502"]
    window_start = iso(sc.detected_dt - timedelta(hours=3))
    result = tools.search_deploys(sc, services=["payments-api"], since=window_start)
    assert result["count"] >= 1
    assert all(d["service"] == "payments-api" for d in result["deploys"])
    # newest first
    stamps = [d["deployed_at"] for d in result["deploys"]]
    assert stamps == sorted(stamps, reverse=True)


@pytest.mark.parametrize("scenario_id", list(SCENARIOS))
def test_runbook_search_prefers_ground_truth(scenario_id):
    """The agent's query recipe must surface the intended runbook first."""
    sc = SCENARIOS[scenario_id]
    top_sig = tools.aggregate_errors(sc, since=None, top=1)["signatures"][0]["signature"]
    query = f"{sc.symptom} {top_sig} {' '.join(sc.services)}"
    from datetime import timedelta

    from app.models import iso

    window_start = iso(sc.detected_dt - timedelta(hours=3))
    suspects = tools.search_deploys(sc, services=sc.services, since=window_start)
    if suspects["deploys"]:
        query += f" {suspects['deploys'][0]['change_summary']}"
    result = tools.search_runbooks(sc, query, top=3)
    assert result["matches"], f"{scenario_id}: no runbook matched"
    assert result["matches"][0]["id"] == sc.ground_truth.runbook_id


# --------------------------------------------------------------------------- #
# Full pipeline
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("scenario_id", list(SCENARIOS))
def test_full_triage_pipeline(scenario_id):
    sc = SCENARIOS[scenario_id]
    run = orchestrator.create_run(sc.id)
    import asyncio

    asyncio.run(orchestrator.execute(run, sc))

    assert run.status == "completed"
    assert run.hypothesis is not None
    h = run.hypothesis
    assert h["confidence"] >= 0.8
    assert h["root_cause"]
    assert h["evidence"], "hypothesis must carry evidence"
    assert h["recommended_actions"]
    assert h["runbook_id"] == sc.ground_truth.runbook_id
    assert h["runbook"]["id"] == sc.ground_truth.runbook_id

    kinds = [e.type for e in run.events]
    assert kinds[0] == "run_started"
    assert kinds[-1] == "run_completed"
    for agent in ("deploy_agent", "log_agent", "runbook_agent", "synthesis_agent"):
        assert f"agent_started" in kinds
        assert any(e.agent == agent and e.type == "agent_started" for e in run.events)
        assert any(e.agent == agent and e.type == "agent_completed" for e in run.events)
    assert sum(1 for k in kinds if k == "tool_call") >= 5
    assert sum(1 for k in kinds if k == "finding") == 3
    assert kinds.count("hypothesis") == 1

    # every agent finding is in the context store
    assert set(run_snapshot_findings(run)) == {"deploy", "logs", "runbooks"}

    # the log agent must actually surface sample lines, whatever the top level is
    logs_finding = next(
        e.data["payload"]
        for e in run.events
        if e.type == "finding" and e.data and e.data["key"] == "logs"
    )
    assert any(lines for lines in logs_finding["samples"].values())
    assert "dominates the error stream" in logs_finding["interpretation"]["summary"]


def run_snapshot_findings(run) -> set[str]:
    return {
        e.data["key"]
        for e in run.events
        if e.type == "finding" and e.data
    }


def test_evidence_is_derived_from_findings_not_hardcoded():
    sc = SCENARIOS["payments-502"]
    context = {
        "deploy": {"suspect": {"service": "payments-api", "version": "v2.31.0",
                               "author": "@dana.k", "risk": "high",
                               "change_summary": "Strict charset validation"},
                   "minutes_before_detection": 2},
        "logs": {"signatures": [{"signature": "payments.invalid_header", "count": 812,
                                 "first_seen": "t", "share": 90.0,
                                 "minutes_after_suspect": 1, "services": ["payments-api"]}]},
        "runbooks": {"matches": [{"title": "Rollback payments-api deployment",
                                  "matched": ["payments"]}]},
    }
    evidence = build_evidence(context)
    assert any("v2.31.0" in e for e in evidence)
    assert any("payments.invalid_header" in e for e in evidence)


def test_extract_json_handles_fences_and_prose():
    raw = 'Here you go:\n```json\n{"confidence": 0.9, "title": "x"}\n```'
    assert _extract_json(raw) == {"confidence": 0.9, "title": "x"}


def test_llm_defaults_to_mock_mode_without_key():
    assert llm.mode == "mock"


def test_mock_log_interpretation_reads_agent_context_shape():
    """The log agent passes signatures at the top level; the mock must read them there."""
    from app.llm import mock_interpret_logs

    out = mock_interpret_logs(
        {
            "incident": {"symptom": "502 spike"},
            "signatures": [
                {
                    "signature": "payments.invalid_header",
                    "count": 812,
                    "share": 47.8,
                    "first_seen": "t",
                    "minutes_after_suspect": 1,
                }
            ],
            "total_errors": 1697,
        }
    )
    assert "payments.invalid_header" in out["summary"]
    assert out["contributing_factors"]


# --------------------------------------------------------------------------- #
# HTTP API
# --------------------------------------------------------------------------- #

def test_api_end_to_end():
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["status"] == "ok"
        assert health["llm_mode"] == "mock"

        scenarios = client.get("/api/scenarios").json()
        assert len(scenarios) == 3
        assert "ground_truth" not in client.get("/api/scenarios/payments-502").json()

        resp = client.post("/api/triage", json={"scenario_id": "payments-502"})
        assert resp.status_code == 200
        run_id = resp.json()["run_id"]

        # poll until the background task finishes
        deadline = time.time() + 15
        snap = None
        while time.time() < deadline:
            snap = client.get(f"/api/triage/{run_id}").json()
            if snap["status"] in ("completed", "failed"):
                break
            time.sleep(0.05)
        assert snap and snap["status"] == "completed", snap
        assert snap["hypothesis"]["runbook_id"] == "rb-payments-rollback"
        assert any(e["type"] == "hypothesis" for e in snap["events"])

        # streaming endpoint replays the full transcript
        with client.stream("GET", f"/api/triage/{run_id}/stream") as stream:
            body = "".join(chunk for chunk in stream.iter_text())
        assert "event: run_started" in body
        assert "event: hypothesis" in body
        assert "event: run_completed" in body

        assert client.post("/api/triage", json={"scenario_id": "nope"}).status_code == 404
        assert client.get("/api/triage/nope").status_code == 404
