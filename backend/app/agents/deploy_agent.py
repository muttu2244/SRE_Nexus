"""Deploy agent: correlate recent deployments with incident onset."""

from __future__ import annotations

from datetime import timedelta

from .. import tools
from ..models import iso
from .base import AgentContext

AGENT = "deploy_agent"


async def run(ctx: AgentContext) -> dict:
    sc = ctx.scenario
    await ctx.start(
        AGENT,
        f"Correlating recent deployments with incident onset for {', '.join(sc.services)}",
    )

    window_start = iso(sc.detected_dt - timedelta(hours=3))
    all_deploys = await ctx.tool(
        AGENT,
        "search_deploys",
        {"since": window_start, "window": "3h"},
        lambda: tools.search_deploys(sc, since=window_start),
        lambda r: f"{r['count']} deploy(s) across all services in the 3h window",
    )
    svc_deploys = await ctx.tool(
        AGENT,
        "search_deploys",
        {"services": sc.services, "since": window_start},
        lambda: tools.search_deploys(sc, services=sc.services, since=window_start),
        lambda r: f"{r['count']} deploy(s) touched affected service(s) {', '.join(sc.services)}",
    )

    # Suspect = most recent deploy to an affected service that landed before detection.
    candidates = [
        d
        for d in svc_deploys["deploys"]
        if sc.detected_dt - _dt(d["deployed_at"]) <= timedelta(minutes=185)
    ]
    suspect = candidates[0] if candidates else None
    minutes_before = None
    if suspect:
        minutes_before = max(
            0, round((sc.detected_dt - _dt(suspect["deployed_at"])).total_seconds() / 60)
        )

    payload = {
        "window_start": window_start,
        "deploys": svc_deploys["deploys"],
        "other_services_seen": sorted(
            {d["service"] for d in all_deploys["deploys"]} - set(sc.services)
        ),
        "suspect": suspect,
        "minutes_before_detection": minutes_before,
    }

    if suspect:
        title = (
            f"Prime suspect: {suspect['service']} {suspect['version']} by {suspect['author']} "
            f"— landed {minutes_before}m before detection"
        )
    else:
        title = "No deploy to affected services in the 2h window before detection"
    await ctx.finding(AGENT, "deploy", title, payload)
    await ctx.done(
        AGENT,
        f"Deploy window analyzed ({len(svc_deploys['deploys'])} candidate(s), "
        f"{'1 suspect identified' if suspect else 'no suspect'})",
    )
    return payload


def _dt(value: str):
    from ..models import parse_iso

    return parse_iso(value)
