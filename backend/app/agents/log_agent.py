"""Log agent: cluster the error stream, pull samples, interpret with the LLM."""

from __future__ import annotations

from datetime import timedelta

from .. import tools
from ..models import iso
from .base import AgentContext

AGENT = "log_agent"


async def run(ctx: AgentContext) -> dict:
    sc = ctx.scenario
    await ctx.start(AGENT, "Clustering the error stream and pulling representative samples")

    window_start = iso(sc.detected_dt - timedelta(minutes=60))
    aggregated = await ctx.tool(
        AGENT,
        "aggregate_errors",
        {"since": window_start, "top": 4},
        lambda: tools.aggregate_errors(sc, since=window_start, top=4),
        lambda r: f"{r['total_errors']} error/warn events clustered into {len(r['signatures'])} pattern(s)",
    )

    signatures = aggregated["signatures"]
    samples: dict[str, list] = {}
    if signatures:
        top = signatures[0]
        raw = await ctx.tool(
            AGENT,
            "search_logs",
            {"signature": top["signature"], "limit": 5},
            lambda: tools.search_logs(
                sc, signature=top["signature"], since=window_start, limit=5
            ),
            lambda r: (
                f"pulled {len(r['logs'])} sample line(s) of `{top['signature']}` "
                f"({r['count']} matched)"
            ),
        )
        samples[top["signature"]] = raw["logs"]

    # Cross-reference: when did the top signature start relative to the deploy suspect?
    deploy_findings = ctx.findings.get("deploy") or {}
    suspect = deploy_findings.get("suspect")
    for sig in signatures:
        sig["minutes_after_suspect"] = None
        if suspect:
            delta = _dt(sig["first_seen"]) - _dt(suspect["deployed_at"])
            sig["minutes_after_suspect"] = round(delta.total_seconds() / 60)

    interpretation = await ctx.llm.interpret_logs(
        {
            "incident": {"symptom": sc.symptom, "services": sc.services, "detected_at": sc.detected_at},
            "signatures": signatures,
            "total_errors": aggregated["total_errors"],
        }
    )

    payload = {
        "window_start": window_start,
        "total_errors": aggregated["total_errors"],
        "signatures": signatures,
        "samples": samples,
        "interpretation": interpretation,
        "reasoning_mode": interpretation.get("reasoning_mode"),
    }

    if signatures:
        top = signatures[0]
        title = (
            f"Dominant error `{top['signature']}` — {top['count']} events "
            f"({top['share']}% of errors), first seen {top['first_seen']}"
        )
    else:
        title = "No significant error signatures in the incident window"
    await ctx.finding(AGENT, "logs", title, payload)
    await ctx.done(
        AGENT,
        f"Log analysis complete: {len(signatures)} signature(s), "
        f"{aggregated['total_errors']} events in window",
    )
    return payload


def _dt(value: str):
    from ..models import parse_iso

    return parse_iso(value)
