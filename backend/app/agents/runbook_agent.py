"""Runbook agent: retrieve the playbooks that match observed signals."""

from __future__ import annotations

from .. import tools
from .base import AgentContext

AGENT = "runbook_agent"


async def run(ctx: AgentContext) -> dict:
    sc = ctx.scenario
    await ctx.start(AGENT, "Retrieving runbooks matching the observed signals")

    logs = ctx.findings.get("logs") or {}
    deploy = ctx.findings.get("deploy") or {}
    top_sig = ((logs.get("signatures") or [{}])[0]).get("signature", "")
    query = f"{sc.symptom} {top_sig} {' '.join(sc.services)}"
    if deploy.get("suspect"):
        query += f" {deploy['suspect']['change_summary']}"

    result = await ctx.tool(
        AGENT,
        "search_runbooks",
        {"query": query, "top": 3},
        lambda: tools.search_runbooks(sc, query, top=3),
        lambda r: (
            f"{len(r['matches'])} runbook(s) matched: "
            + ", ".join(f"{m['title']} (score {m['score']})" for m in r["matches"])
        ),
    )

    matches = result["matches"]
    payload = {"query": query, "matches": matches, "best": matches[0] if matches else None}
    title = (
        f"Best-fit runbook: '{matches[0]['title']}' (score {matches[0]['score']})"
        if matches
        else "No runbook matched the observed signals"
    )
    await ctx.finding(AGENT, "runbooks", title, payload)
    await ctx.done(AGENT, f"Runbook retrieval complete ({len(matches)} match(es))")
    return payload
