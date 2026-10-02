"""Deterministic tools the agents call during triage. No LLM involved.

These stand in for the integrations a production version would have (GitHub releases,
Datadog/ELK, an internal runbook wiki) — same signatures, simulated backing data.
"""

from __future__ import annotations

import re

from .models import Scenario, parse_iso

_STOPWORDS = {
    "the", "a", "an", "for", "and", "or", "of", "to", "in", "on", "at", "with",
    "from", "is", "are", "by", "into", "via",
}


def search_deploys(
    scenario: Scenario,
    services: list[str] | None = None,
    since: str | None = None,
    limit: int = 12,
) -> dict:
    """Deploys newest-first, optionally filtered by service and time window."""
    since_dt = parse_iso(since) if since else None
    out = []
    for d in scenario.deploys:
        if services and d.service not in services:
            continue
        deployed = parse_iso(d.deployed_at)
        if since_dt and deployed < since_dt:
            continue
        out.append(
            {
                "id": d.id,
                "service": d.service,
                "version": d.version,
                "author": d.author,
                "deployed_at": d.deployed_at,
                "change_summary": d.change_summary,
                "files": d.files,
                "risk": d.risk,
                "commit": d.commit,
            }
        )
    out.sort(key=lambda x: x["deployed_at"], reverse=True)
    return {"count": len(out), "deploys": out[:limit]}


def aggregate_errors(scenario: Scenario, since: str | None = None, top: int = 4) -> dict:
    """Cluster ERROR/WARN logs by pattern id and rank by volume."""
    since_dt = parse_iso(since) if since else None
    groups: dict[str, dict] = {}
    total = 0
    for e in scenario.logs:
        if e.level not in ("ERROR", "WARN"):
            continue
        if since_dt and parse_iso(e.ts) < since_dt:
            continue
        total += 1
        g = groups.setdefault(
            e.sig,
            {
                "signature": e.sig,
                "count": 0,
                "first_seen": e.ts,
                "last_seen": e.ts,
                "sample": e.message,
                "trace_id": e.trace_id,
                "services": set(),
                "levels": set(),
            },
        )
        g["count"] += 1
        if e.ts < g["first_seen"]:
            g["first_seen"] = e.ts
            g["sample"], g["trace_id"] = e.message, e.trace_id
        if e.ts > g["last_seen"]:
            g["last_seen"] = e.ts
        g["services"].add(e.service)
        g["levels"].add(e.level)

    ranked = sorted(groups.values(), key=lambda g: g["count"], reverse=True)[:top]
    for g in ranked:
        g["services"] = sorted(g["services"])
        g["levels"] = sorted(g["levels"])
        g["share"] = round(100 * g["count"] / total, 1) if total else 0.0
    return {"total_errors": total, "signatures": ranked}


def search_logs(
    scenario: Scenario,
    signature: str | None = None,
    level: str | None = None,
    since: str | None = None,
    limit: int = 6,
) -> dict:
    """Fetch raw log lines for inspection."""
    since_dt = parse_iso(since) if since else None
    rows = []
    for e in scenario.logs:
        if signature and e.sig != signature:
            continue
        if level and e.level != level:
            continue
        if since_dt and parse_iso(e.ts) < since_dt:
            continue
        rows.append(
            {
                "ts": e.ts,
                "service": e.service,
                "level": e.level,
                "message": e.message,
                "host": e.host,
                "trace_id": e.trace_id,
                "sig": e.sig,
            }
        )
    rows.sort(key=lambda r: r["ts"])
    return {"count": len(rows), "logs": rows[:limit]}


def search_runbooks(scenario: Scenario, query: str, top: int = 3) -> dict:
    """Keyword-score runbooks against a free-text query (title > tags > body)."""
    tokens = [
        t for t in re.findall(r"[a-z0-9]+", query.lower())
        if t not in _STOPWORDS and len(t) > 2
    ]
    tokens = list(dict.fromkeys(tokens))  # dedupe, keep order
    scored = []
    for rb in scenario.runbooks:
        title = rb.title.lower()
        tags = set(rb.tags)
        body = " ".join(rb.steps).lower()
        matched: list[str] = []
        score = 0
        for t in tokens:
            hit = False
            # Curated tags are the strongest signal, then title, then runbook body.
            if t in tags:
                score += 5
                hit = True
            if t in title:
                score += 4
                hit = True
            if t in body:
                score += 1
                hit = True
            if hit:
                matched.append(t)
        # A runbook that names the affected service outright is a better fit.
        if any(svc in rb.title or svc in tags for svc in scenario.services):
            score += 2
        if score > 0:
            scored.append(
                {
                    "id": rb.id,
                    "title": rb.title,
                    "tags": rb.tags,
                    "owner": rb.owner,
                    "path": rb.path,
                    "score": score,
                    "matched": matched,
                    "steps": rb.steps,
                }
            )
    scored.sort(key=lambda r: r["score"], reverse=True)
    return {"query": query, "tokens": tokens, "matches": scored[:top]}
