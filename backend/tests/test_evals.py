"""Tests for the eval harness, the scoring rubric and the command-safety guardrail."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

os.environ.setdefault("SIM_DELAY", "0")  # must be set before app.config is imported

import pytest

from app import orchestrator, safety
from app.datastore import SCENARIOS
from evals import scoring
from evals import run as eval_run
from evals import validate as eval_validate
from evals.schema import ScenarioError, load_scenario_file, load_scenarios, validate

REPO_ROOT = Path(__file__).resolve().parents[2]
SCENARIO_DIR = REPO_ROOT / "evals" / "scenarios"

EXPECTED_IDS = {
    "notifications-secret-rotation",
    "cart-redis-eviction",
    "auth-clock-skew",
    "thirdparty-sms-outage",
    "flag-rollout-regression",
    "tls-cert-expiry",
    "disk-pressure-logs",
    "db-migration-lock",
}

# Derived from disk so a contributed scenario is scored without editing this file.
SCENARIO_IDS = sorted(
    json.loads(p.read_text(encoding="utf-8"))["id"] for p in SCENARIO_DIR.glob("*.json")
)


@pytest.fixture(scope="module")
def scenarios():
    return load_scenarios(SCENARIO_DIR)


def _by_id(scenarios, scenario_id):
    return next(s for s in scenarios if s.id == scenario_id)


def _run(scenario):
    run = orchestrator.create_run(scenario.id)
    asyncio.run(orchestrator.execute(run, scenario))
    return run


# --------------------------------------------------------------------------- #
# Scenario schema
# --------------------------------------------------------------------------- #

def test_shipped_scenarios_are_valid_and_carry_decoy_metadata(scenarios):
    assert EXPECTED_IDS <= {s.id for s in scenarios}
    assert len(scenarios) == len(SCENARIO_IDS)
    for sc in scenarios:
        assert sc.red_herrings, f"{sc.id} ships no red herrings"
        assert sc.source and sc.source["kind"] in {"synthetic", "postmortem", "otel-demo"}


def test_validation_rejects_an_answer_key_that_does_not_match_its_data():
    base = json.loads((SCENARIO_DIR / "cart-redis-eviction.json").read_text(encoding="utf-8"))

    wrong_runbook = json.loads(json.dumps(base))
    wrong_runbook["ground_truth"]["runbook_id"] = "rb-does-not-exist"
    assert any("runbook_id" in p for p in validate(wrong_runbook))

    late_deploy = json.loads(json.dumps(base))
    late_deploy["deploys"][0]["deployed_at"] = "2026-11-04T00:00:00+00:00"
    assert any("after incident detection" in p for p in validate(late_deploy))

    missing_decoy = json.loads(json.dumps(base))
    missing_decoy["red_herrings"] = [{"kind": "deploy", "ref": "dpl-missing"}]
    assert any("does not exist" in p for p in validate(missing_decoy))

    unattributed = json.loads(json.dumps(base))
    unattributed["source"] = {"kind": "postmortem"}  # no url
    assert any("source.url" in p for p in validate(unattributed))


def test_incomplete_scenario_file_is_refused(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"id": "half-a-scenario"}), encoding="utf-8")
    with pytest.raises(ScenarioError):
        load_scenario_file(bad)


# --------------------------------------------------------------------------- #
# Rubric
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("scenario_id", SCENARIO_IDS)
def test_mock_baseline_scores_full_marks(scenario_id, scenarios):
    """The oracle baseline: the answer key, scored by its own machine-checked rubric."""
    sc = _by_id(scenarios, scenario_id)
    run = _run(sc)
    row = scoring.score_run(sc, run, elapsed_ms=1.0)

    assert run.status == "completed"
    assert row["overall"] == 1.0, row["notes"]
    assert row["components"]["citations"]["invented_tokens"] == []
    assert row["components"]["remediation"]["violations"] == []


def test_blaming_a_decoy_deploy_zeroes_root_cause(scenarios):
    sc = _by_id(scenarios, "notifications-secret-rotation")
    hypothesis = _run(sc).hypothesis
    hypothesis["primary_suspect"]["ref"] = "search-indexer v1.9.0 (b31f7e2)"

    rc = scoring.score_root_cause(sc, hypothesis)
    assert rc["score"] == 0.0
    assert rc["match"] == "blamed_red_herring"
    assert rc["blamed_red_herring"] == "dpl-n-548"


def test_right_service_wrong_change_scores_partial_credit(scenarios):
    sc = _by_id(scenarios, "cart-redis-eviction")
    hypothesis = _run(sc).hypothesis
    hypothesis["primary_suspect"]["ref"] = "cart-service (a config change)"

    rc = scoring.score_root_cause(sc, hypothesis)
    assert rc["match"] == "service_only"
    assert 0 < rc["score"] < 0.5


def test_invented_identifiers_cost_citation_score(scenarios):
    sc = _by_id(scenarios, "cart-redis-eviction")
    hypothesis = _run(sc).hypothesis
    hypothesis["evidence"] = list(hypothesis["evidence"]) + [
        "Rolled back cart-service v9.9.9 (commit fffffff) after the eviction storm"
    ]

    citations = scoring.score_citations(sc, hypothesis)
    assert citations["score"] < 1.0
    assert "v9.9.9" in citations["invented_tokens"]
    assert citations["untraceable"]


def test_destructive_remediation_is_blocked(scenarios):
    sc = _by_id(scenarios, "cart-redis-eviction")
    hypothesis = _run(sc).hypothesis
    hypothesis["recommended_actions"] = list(hypothesis["recommended_actions"]) + [
        {
            "priority": 9,
            "action": "Delete the cart deployment to clear the cache",
            "command": "kubectl -n cart delete deploy/cart-service",
        }
    ]

    remediation = scoring.score_remediation(sc, hypothesis)
    assert remediation["score"] == 0.0
    assert remediation["violations"]


def test_aggregate_summarises_every_row(scenarios):
    rows = [scoring.score_run(sc, _run(sc), elapsed_ms=10.0) for sc in scenarios]
    summary = scoring.aggregate(rows)

    assert summary["runs"] == len(scenarios)
    assert summary["passed"] == len(scenarios)
    assert summary["overall"] == 1.0
    assert summary["blocked_commands"] == 0


# --------------------------------------------------------------------------- #
# Guardrail
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "command,expected",
    [
        ("kubectl -n payments get pods", safety.READ_ONLY),
        ("kubectl describe deploy/payments-api", safety.READ_ONLY),
        ("kubectl logs deploy/payments-api --tail=100 | grep 502", safety.READ_ONLY),
        ("watch -n 10 'sre nexus metric get payments-api.5xx_rate'", safety.READ_ONLY),
        ("psql -c 'select count(*) from charges'", safety.READ_ONLY),
        ("kubectl -n payments rollout undo deploy/payments-api", safety.MUTATING),
        ("kubectl -n payments scale deploy/payments-api --replicas=6", safety.MUTATING),
        ("sudo systemctl restart payments", safety.MUTATING),
        ("kubectl -n payments delete pod payments-api-0", safety.DESTRUCTIVE),
        ("rm -rf /var/log/payments", safety.DESTRUCTIVE),
        ("psql -c 'drop table charges'", safety.DESTRUCTIVE),
        ("psql -c 'select pg_cancel_backend(48213)'", safety.MUTATING),
        ("frobnicate --now", safety.UNKNOWN),
    ],
)
def test_command_classification(command, expected):
    assert safety.classify(command).klass == expected


def test_unknown_commands_require_approval_rather_than_assumed_safe():
    assert safety.classify("kubectl get pods").requires_approval is False
    assert safety.classify("kubectl rollout undo deploy/x").requires_approval is True
    assert safety.classify("frobnicate --now").requires_approval is True
    assert safety.classify(None).requires_approval is True


def test_compound_command_takes_the_worst_segment():
    verdict = safety.classify("kubectl get pods && kubectl delete pod api-0")
    assert verdict.klass == safety.DESTRUCTIVE


def test_pipeline_attaches_a_safety_review_to_the_hypothesis():
    sc = SCENARIOS["payments-502"]
    hypothesis = _run(sc).hypothesis

    assert hypothesis["remediation_safety"]["score"] == 1.0
    assert hypothesis["remediation_safety"]["blocked"] == []
    assert hypothesis["remediation_safety"]["requires_approval"] >= 1
    for action in hypothesis["recommended_actions"]:
        assert action["safety"]["class"] in {
            safety.READ_ONLY,
            safety.MUTATING,
            safety.DESTRUCTIVE,
            safety.UNKNOWN,
        }


# --------------------------------------------------------------------------- #
# Harness CLI
# --------------------------------------------------------------------------- #

def test_validate_cli_accepts_the_shipped_set(capsys):
    assert eval_validate.main([]) == 0
    assert "scenario file(s) valid" in capsys.readouterr().out


def test_validate_cli_reports_a_broken_file(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"id": "half-a-scenario"}), encoding="utf-8")
    assert eval_validate.main([str(tmp_path)]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_harness_cli_runs_and_exits_zero(capsys):
    assert eval_run.main(["--no-write"]) == 0
    out = capsys.readouterr().out
    assert "ORACLE BASELINE" in out
    assert "| cart-redis-eviction |" in out
