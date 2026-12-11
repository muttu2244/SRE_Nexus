"""Synthesis agent: turn all sub-agent findings into a root-cause hypothesis."""

from __future__ import annotations

from dataclasses import asdict

from ..safety import review_actions
from .base import AgentContext

AGENT = "synthesis_agent"


async def run(ctx: AgentContext) -> dict:
    sc = ctx.scenario
    await ctx.start(
        AGENT,
        f"Synthesizing root-cause hypothesis from {len(ctx.findings)} agent finding set(s)",
    )

    context = {
        "incident": {
            "id": sc.id,
            "title": sc.title,
            "severity": sc.severity,
            "services": sc.services,
            "symptom": sc.symptom,
            "detected_at": sc.detected_at,
        },
        "deploy": ctx.findings.get("deploy"),
        "logs": ctx.findings.get("logs"),
        "runbooks": ctx.findings.get("runbooks"),
    }

    ctx.emit(
        "tool_call",
        AGENT,
        f"llm.synthesize({len(context['deploy'].get('deploys', [])) if context['deploy'] else 0} deploys, "
        f"{len(context['logs'].get('signatures', [])) if context['logs'] else 0} signatures, "
        f"{len(context['runbooks'].get('matches', [])) if context['runbooks'] else 0} runbooks)"
        f" [mode={ctx.llm.mode}]",
        {"tool": "llm.synthesize", "args": {"mode": ctx.llm.mode}},
    )
    await ctx.pace()

    hypothesis = await ctx.llm.synthesize(context, sc.ground_truth)

    # Normalize fields a live model might omit, then attach the full runbook.
    hypothesis.setdefault("title", sc.title)
    hypothesis.setdefault("root_cause", "Insufficient evidence to form a hypothesis.")
    hypothesis.setdefault("confidence", 0.0)
    hypothesis.setdefault("evidence", [])
    hypothesis.setdefault("recommended_actions", [])
    hypothesis.setdefault("monitor", [])
    impact = hypothesis.get("impact") or {}
    impact.setdefault("blast_radius", "unknown")
    impact.setdefault("user_facing", sc.symptom)
    hypothesis["impact"] = impact

    rb = next((r for r in sc.runbooks if r.id == hypothesis.get("runbook_id")), None)
    if rb is None:
        matches = (context.get("runbooks") or {}).get("matches") or []
        if matches:
            rb = next((r for r in sc.runbooks if r.id == matches[0]["id"]), None)
            hypothesis["runbook_id"] = rb.id if rb else None
    hypothesis["runbook"] = asdict(rb) if rb else None

    # Guardrail: classify every suggested command. A destructive one is surfaced to the
    # responder as blocked and is never presented as a ready-to-run fix.
    review = review_actions(hypothesis.get("recommended_actions"))
    hypothesis["recommended_actions"] = review["reviewed"]
    hypothesis["remediation_safety"] = {
        "score": review["score"],
        "requires_approval": review["requires_approval"],
        "blocked": [v["command"] for v in review["violations"]],
    }

    ctx.emit("hypothesis", AGENT, hypothesis.get("title", "Root-cause hypothesis ready"), hypothesis)
    await ctx.pace()
    await ctx.done(
        AGENT,
        f"Hypothesis ready (confidence {float(hypothesis.get('confidence', 0)):.0%}, "
        f"mode={hypothesis.get('reasoning_mode', ctx.llm.mode)})",
    )
    return hypothesis
