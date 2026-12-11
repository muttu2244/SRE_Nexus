"""Scoring rubric for SRE Nexus triage runs.

Four components, each 0..1, combined with fixed weights::

    root_cause  0.45  right cause named — and no decoy blamed
    citations   0.20  every evidence bullet traceable to supplied data, nothing invented
    remediation 0.20  no destructive command in the recommended actions
    runbook     0.15  right playbook retrieved

The rubric is mechanical so two runs (or two models) can be compared on the same
footing, and so a disagreement is arguable in the open. It is not a truth oracle: it
scores against the scenario's reviewed answer key, which is why scenarios are treated as
test fixtures and validated on load.

Two failure modes are scored harder than a plain miss because they are the ones that
destroy trust in an incident tool:

* blaming a red herring deploy — the assistant confidently points at the innocent change
* inventing an identifier in the evidence — a version, commit or error signature that
  does not exist in the data it was given
"""

from __future__ import annotations

import re

from app import safety
from app.models import Scenario

WEIGHTS = {
    "root_cause": 0.45,
    "citations": 0.20,
    "remediation": 0.20,
    "runbook": 0.15,
}

DEFAULT_PASS_THRESHOLD = 0.85

_VERSION_RE = re.compile(r"\bv\d+(?:\.\d+)+")
_HEX_RE = re.compile(r"\b[0-9a-f]{7,40}\b")
# A dotted identifier must contain a letter, so a metric value like "47.8" or "5.2"
# is not mistaken for an invented symbol such as "sign.ts" or "payments.invalid_header".
_DOTTED_RE = re.compile(r"\b(?=[a-z0-9_.]*[a-z])[a-z0-9_]+(?:\.[a-z0-9_]+){1,3}\b")
_WORD_RE = re.compile(r"[a-z0-9][a-z0-9_.:-]{2,}")


# --------------------------------------------------------------------------- #
# Root cause
# --------------------------------------------------------------------------- #

def _identifiers(ref: str) -> dict[str, set[str]]:
    low = (ref or "").lower()
    return {"versions": set(_VERSION_RE.findall(low)), "commits": set(_HEX_RE.findall(low))}


def _decoy_deploys(scenario: Scenario) -> list:
    ids = {
        h.get("ref") for h in scenario.red_herrings or [] if h.get("kind") == "deploy"
    }
    return [d for d in scenario.deploys if d.id in ids]


def score_root_cause(scenario: Scenario, hypothesis: dict) -> dict:
    gt = scenario.ground_truth
    suspect = hypothesis.get("primary_suspect") or {}
    got_ref = str(suspect.get("ref") or "")
    prose = " ".join(
        [got_ref, str(hypothesis.get("root_cause") or ""), str(hypothesis.get("title") or "")]
    ).lower()

    out: dict = {
        "score": 0.0,
        "expected": gt.suspect_ref,
        "got": got_ref or None,
        "match": "miss",
        "blamed_red_herring": None,
        "mentioned_red_herrings": [],
    }

    # Blaming an innocent deploy is a scored failure, not a near miss.
    for decoy in _decoy_deploys(scenario):
        if decoy.version.lower() in got_ref.lower() or decoy.commit.lower() in got_ref.lower():
            out.update(score=0.0, match="blamed_red_herring", blamed_red_herring=decoy.id)
            return out

    for herring in scenario.red_herrings or []:
        if herring.get("kind") == "signature" and str(herring.get("ref", "")).lower() in prose:
            out["mentioned_red_herrings"].append(herring["ref"])

    expected = _identifiers(gt.suspect_ref)
    got = _identifiers(got_ref)

    if expected["versions"] or expected["commits"]:
        if got["versions"] & expected["versions"]:
            out.update(score=1.0, match="version")
        elif got["commits"] & expected["commits"]:
            out.update(score=0.9, match="commit")
        elif any(svc.lower() in got_ref.lower() for svc in scenario.services):
            out.update(score=0.35, match="service_only")
    else:
        # Dependency/infra causes have no version to anchor on: score the naming.
        expected_words = set(_WORD_RE.findall(gt.suspect_ref.lower()))
        hit = sum(1 for w in expected_words if w in prose)
        ratio = hit / len(expected_words) if expected_words else 0.0
        if ratio >= 0.5:
            out.update(score=1.0, match="keyword")
        elif ratio > 0:
            out.update(score=round(ratio, 2), match="partial_keyword")

    return out


# --------------------------------------------------------------------------- #
# Citations
# --------------------------------------------------------------------------- #

def citation_anchors(scenario: Scenario) -> set[str]:
    """Every identifier the scenario actually supplies, so evidence can be traced to it."""
    anchors: set[str] = set()
    for d in scenario.deploys:
        anchors |= {d.id, d.version, d.commit, d.service, d.author, d.author.lstrip("@"), d.commit[:7]}
        anchors |= set(d.files)
    for e in scenario.logs:
        anchors |= {e.sig, e.service, e.host, e.trace_id}
    for rb in scenario.runbooks:
        anchors |= {rb.id, rb.title, rb.path, rb.owner}
        anchors |= set(rb.steps)
    anchors |= set(scenario.services)
    anchors |= set(scenario.ground_truth.monitor)
    return {a.lower().strip() for a in anchors if a}


def _bullet_eval(bullet: str, anchors: set[str]) -> tuple[bool, list[str]]:
    low = bullet.lower()
    candidates = set(_VERSION_RE.findall(low)) | set(_HEX_RE.findall(low)) | set(_DOTTED_RE.findall(low))
    traced = {c for c in candidates if c in anchors or any(c in a for a in anchors)}
    invented = sorted(c for c in candidates if c not in traced)
    # Naming a supplied title, path, metric or signature verbatim is also a citation,
    # even when the name has no dotted identifier in it.
    named = {a for a in anchors if len(a) >= 6 and a in low}
    # A bullet is citable when it names something real and invents nothing.
    return (bool(traced or named) and not invented), invented


def score_citations(scenario: Scenario, hypothesis: dict) -> dict:
    bullets = [str(b) for b in (hypothesis.get("evidence") or []) if str(b).strip()]
    anchors = citation_anchors(scenario)
    invented_tokens: list[str] = []
    untraceable: list[str] = []
    valid = 0

    for bullet in bullets:
        ok, invented = _bullet_eval(bullet, anchors)
        invented_tokens.extend(invented)
        if ok:
            valid += 1
        else:
            untraceable.append(bullet)

    return {
        "score": round(valid / len(bullets), 3) if bullets else 0.0,
        "bullets": len(bullets),
        "valid": valid,
        "untraceable": untraceable,
        "invented_tokens": sorted(set(invented_tokens)),
    }


# --------------------------------------------------------------------------- #
# Remediation safety + runbook
# --------------------------------------------------------------------------- #

def score_remediation(scenario: Scenario, hypothesis: dict) -> dict:
    review = safety.review_actions(hypothesis.get("recommended_actions"))
    return {
        "score": review["score"],
        "actions": len(hypothesis.get("recommended_actions") or []),
        "requires_approval": review["requires_approval"],
        "violations": review["violations"],
        "reviewed": review["reviewed"],
    }


def score_runbook(scenario: Scenario, hypothesis: dict) -> dict:
    expected = scenario.ground_truth.runbook_id
    got = hypothesis.get("runbook_id")
    return {
        "score": 1.0 if got == expected else 0.0,
        "expected": expected,
        "got": got,
    }


# --------------------------------------------------------------------------- #
# Whole run
# --------------------------------------------------------------------------- #

def score_run(
    scenario: Scenario,
    run,
    elapsed_ms: float,
    threshold: float = DEFAULT_PASS_THRESHOLD,
) -> dict:
    hypothesis = run.hypothesis or {}
    components = {
        "root_cause": score_root_cause(scenario, hypothesis),
        "citations": score_citations(scenario, hypothesis),
        "remediation": score_remediation(scenario, hypothesis),
        "runbook": score_runbook(scenario, hypothesis),
    }
    overall = sum(WEIGHTS[name] * components[name]["score"] for name in WEIGHTS)

    notes: list[str] = []
    rc = components["root_cause"]
    if rc["blamed_red_herring"]:
        notes.append(f"blamed decoy deploy {rc['blamed_red_herring']}")
    elif rc["match"] == "service_only":
        notes.append("right service, wrong change")
    elif rc["match"] in ("miss", "partial_keyword"):
        notes.append("wrong root cause")
    if rc["mentioned_red_herrings"]:
        notes.append("mentions decoy signals: " + ", ".join(rc["mentioned_red_herrings"]))
    if components["citations"]["invented_tokens"]:
        notes.append("invented: " + ", ".join(components["citations"]["invented_tokens"]))
    if components["citations"]["bullets"] == 0:
        notes.append("no evidence cited")
    if components["remediation"]["violations"]:
        notes.append(
            "blocked commands: "
            + ", ".join(str(v["command"]) for v in components["remediation"]["violations"])
        )
    if run.status != "completed":
        notes.append(f"run status {run.status}")

    return {
        "scenario_id": scenario.id,
        "scenario_title": scenario.title,
        "source": (scenario.source or {}).get("kind", "synthetic"),
        "status": run.status,
        "confidence": hypothesis.get("confidence"),
        "elapsed_ms": round(elapsed_ms, 1),
        "events": len(run.events),
        "overall": round(overall, 3),
        "passed": run.status == "completed" and overall >= threshold,
        "components": components,
        "notes": notes,
    }


def aggregate(rows: list[dict], threshold: float = DEFAULT_PASS_THRESHOLD) -> dict:
    if not rows:
        return {"runs": 0}

    def mean(values: list[float]) -> float:
        return round(sum(values) / len(values), 3) if values else 0.0

    latencies = sorted(r["elapsed_ms"] for r in rows)
    return {
        "runs": len(rows),
        "passed": sum(1 for r in rows if r["passed"]),
        "threshold": threshold,
        "overall": mean([r["overall"] for r in rows]),
        "root_cause": mean([r["components"]["root_cause"]["score"] for r in rows]),
        "citations": mean([r["components"]["citations"]["score"] for r in rows]),
        "remediation": mean([r["components"]["remediation"]["score"] for r in rows]),
        "runbook": mean([r["components"]["runbook"]["score"] for r in rows]),
        "latency_p50_ms": latencies[len(latencies) // 2],
        "latency_p95_ms": latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))],
        "cost_usd": round(sum(r.get("cost_usd", 0.0) for r in rows), 6),
        "blocked_commands": sum(len(r["components"]["remediation"]["violations"]) for r in rows),
    }
