"""Scenario schema for the evaluation harness.

Eval scenarios live as JSON so a case can be contributed from an incident postmortem
without touching Python. The schema is the same one the demo datastore builds in code:
deploys, logs, runbooks, and a reviewed ground-truth answer key, plus two eval-only
fields:

    source        where the case came from (``postmortem``, ``synthetic``, ``otel-demo``)
                  with an optional URL, so a reviewer can check the claim
    red_herrings  decoys that look plausible but are *not* the cause: a neighbouring
                  deploy, a noisy pre-existing error signature. Scoring penalises a
                  hypothesis that blames one.

Validation is strict on purpose. A scenario with an answer key that does not line up
with its own data silently produces a meaningless score, so we refuse to run it.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.models import Deploy, GroundTruth, LogEntry, Runbook, Scenario, parse_iso

REQUIRED_FIELDS = (
    "id",
    "title",
    "severity",
    "services",
    "symptom",
    "summary",
    "detected_at",
    "deploys",
    "logs",
    "runbooks",
    "ground_truth",
)

REQUIRED_GT_FIELDS = (
    "headline",
    "root_cause",
    "confidence",
    "suspect_kind",
    "suspect_ref",
    "suspect_summary",
    "blast_radius",
    "user_facing",
    "actions",
    "monitor",
    "runbook_id",
)

VALID_SOURCES = {"postmortem", "synthetic", "otel-demo"}


class ScenarioError(ValueError):
    """Raised when a scenario file cannot be trusted as a test fixture."""


def _build(data: dict) -> Scenario:
    return Scenario(
        id=data["id"],
        title=data["title"],
        severity=data["severity"],
        services=list(data["services"]),
        symptom=data["symptom"],
        summary=data["summary"],
        detected_at=data["detected_at"],
        deploys=[Deploy(**d) for d in data["deploys"]],
        logs=[LogEntry(**e) for e in data["logs"]],
        runbooks=[Runbook(**r) for r in data["runbooks"]],
        ground_truth=GroundTruth(**data["ground_truth"]),
        source=data.get("source"),
        red_herrings=list(data.get("red_herrings") or []),
    )


def validate(data: dict) -> list[str]:
    """Return every problem with a scenario dict. Empty list means it is runnable."""
    problems: list[str] = []

    for name in REQUIRED_FIELDS:
        if name not in data:
            problems.append(f"missing field '{name}'")
    if problems:
        return problems

    gt = data["ground_truth"]
    for name in REQUIRED_GT_FIELDS:
        if name not in gt:
            problems.append(f"ground_truth missing '{name}'")
    if problems:
        return problems

    if not data["services"]:
        problems.append("no affected services")
    if not str(data["severity"]).startswith("SEV-"):
        problems.append(f"severity '{data['severity']}' is not SEV-*")
    if not 0 <= float(gt["confidence"]) <= 1:
        problems.append("ground_truth.confidence must be in 0..1")

    try:
        detected = parse_iso(data["detected_at"])
    except Exception:
        return problems + [f"detected_at '{data['detected_at']}' is not ISO-8601"]

    deploy_ids: set[str] = set()
    for d in data["deploys"]:
        if d["id"] in deploy_ids:
            problems.append(f"duplicate deploy id '{d['id']}'")
        deploy_ids.add(d["id"])
        try:
            parse_iso(d["deployed_at"])
        except Exception:
            problems.append(f"deploy {d['id']}: deployed_at is not ISO-8601")
        else:
            if parse_iso(d["deployed_at"]) > detected:
                problems.append(f"deploy {d['id']} lands after incident detection")

    signatures = set()
    for e in data["logs"]:
        signatures.add(e["sig"])
        try:
            parse_iso(e["ts"])
        except Exception:
            problems.append(f"log {e['sig']}: ts is not ISO-8601")

    runbook_ids = {r["id"] for r in data["runbooks"]}
    if not runbook_ids:
        problems.append("no runbooks")
    if gt["runbook_id"] not in runbook_ids:
        problems.append(f"ground_truth.runbook_id '{gt['runbook_id']}' is not in runbooks")

    # The answer key must be findable in the data it claims to describe.
    suspect_ref = str(gt["suspect_ref"])
    ref_services = [s for s in data["services"] if s in suspect_ref]
    if gt["suspect_kind"] == "deploy":
        if not any(d["service"] in suspect_ref for d in data["deploys"]):
            problems.append(f"suspect_ref '{suspect_ref}' names no deployed service")
        if not any(d["version"] in suspect_ref or d["commit"] in suspect_ref for d in data["deploys"]):
            problems.append(f"suspect_ref '{suspect_ref}' names no deploy version or commit")
    elif not ref_services and not suspect_ref:
        problems.append("suspect_ref is empty")

    if not gt["actions"]:
        problems.append("ground_truth has no recommended actions")

    for decoy in data.get("red_herrings") or []:
        kind = decoy.get("kind")
        if kind == "deploy" and decoy.get("ref") not in deploy_ids:
            problems.append(f"red herring deploy '{decoy.get('ref')}' does not exist")
        elif kind == "signature" and decoy.get("ref") not in signatures:
            problems.append(f"red herring signature '{decoy.get('ref')}' does not exist")
        elif kind not in ("deploy", "signature"):
            problems.append(f"red herring kind '{kind}' is not deploy|signature")

    source = data.get("source")
    if source:
        if source.get("kind") not in VALID_SOURCES:
            problems.append(f"source.kind '{source.get('kind')}' is not one of {sorted(VALID_SOURCES)}")
        if source.get("kind") == "postmortem" and not source.get("url"):
            problems.append("a postmortem-sourced scenario must carry source.url")

    return problems


def load_scenario_file(path: Path) -> Scenario:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ScenarioError(f"{path.name}: invalid JSON ({exc})") from exc

    problems = validate(data)
    if problems:
        raise ScenarioError(f"{path.name}: " + "; ".join(problems))
    return _build(data)


def load_scenarios(directory: Path | str) -> list[Scenario]:
    """Load and validate every ``*.json`` scenario in a directory, sorted by id."""
    directory = Path(directory)
    if not directory.is_dir():
        raise ScenarioError(f"scenario directory not found: {directory}")
    files = sorted(directory.glob("*.json"))
    if not files:
        raise ScenarioError(f"no scenarios in {directory}")

    scenarios = [load_scenario_file(p) for p in files]
    ids = [s.id for s in scenarios]
    duplicates = {i for i in ids if ids.count(i) > 1}
    if duplicates:
        raise ScenarioError(f"duplicate scenario ids: {sorted(duplicates)}")
    return sorted(scenarios, key=lambda s: s.id)
