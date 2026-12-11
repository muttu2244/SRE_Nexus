"""LLM client.

Talks to any OpenAI-compatible chat completions endpoint when ``LLM_API_KEY`` is set
(OpenAI, OpenRouter, vLLM, Ollama, ...). Without a key it runs in ``mock`` mode where
every LLM touchpoint is answered by a deterministic local implementation, so the whole
agent pipeline works offline for demos and tests.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

import httpx

from .config import settings
from .models import GroundTruth

log = logging.getLogger("sre_nexus.llm")


SYNTH_SYSTEM = (
    "You are the lead SRE synthesizing an incident triage run. You receive a symptom "
    "and structured findings from three sub-agents (deployments, logs, runbooks). "
    "Produce a precise root-cause hypothesis. Draw evidence ONLY from the supplied "
    "findings. Respond with STRICT JSON, no prose, no markdown fences, matching:\n"
    "{\n"
    '  "title": str,                     // short incident headline\n'
    '  "root_cause": str,                // 1-2 sentences, precise\n'
    '  "confidence": number,             // 0..1\n'
    '  "primary_suspect": {"kind": "deploy|config|dependency|infra|code", "ref": str, "summary": str},\n'
    '  "evidence": [str],                // bullets drawn from findings\n'
    '  "impact": {"blast_radius": str, "user_facing": str},\n'
    '  "recommended_actions": [{"priority": int, "action": str, "command": str|null}],\n'
    '  "monitor": [str],                 // metrics/queries to watch after remediation\n'
    '  "runbook_id": str                 // best-fit runbook id from runbook findings\n'
    "}"
)

INTERPRET_SYSTEM = (
    "You are a log-analysis agent inside an incident-response pipeline. Given aggregated "
    "error signatures, return STRICT JSON (no prose, no fences):\n"
    "{\n"
    '  "summary": str,                   // 1-2 sentences: what the logs say\n'
    '  "contributing_factors": [str]     // observed factors, hypotheses welcome\n'
    "}"
)


def _extract_json(raw: str) -> dict:
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"no JSON object in model output: {raw[:200]!r}")
    return json.loads(text[start : end + 1])


# --------------------------------------------------------------------------- #
# Deterministic mock implementations
# --------------------------------------------------------------------------- #

def build_evidence(context: dict) -> list[str]:
    """Evidence bullets assembled from the sub-agentic findings (shared by both modes)."""
    evidence: list[str] = []
    deploy = context.get("deploy") or {}
    logs = context.get("logs") or {}
    runbooks = context.get("runbooks") or {}

    suspect = deploy.get("suspect")
    if suspect:
        evidence.append(
            f"Deploy {suspect['service']} {suspect['version']} by {suspect['author']} landed "
            f"{deploy.get('minutes_before_detection')}m before incident detection "
            f"(risk={suspect['risk']}, change: {suspect['change_summary']})"
        )

    sigs = logs.get("signatures") or []
    if sigs:
        top = sigs[0]
        line = (
            f"Dominant error `{top['signature']}` first seen {top['first_seen']} — "
            f"{top['count']} events ({top.get('share', '?')}% of errors)"
        )
        if top.get("sample"):
            line += f", sample: {top['sample']!r}"
        evidence.append(line)
        if suspect and top.get("minutes_after_suspect") is not None:
            m = top["minutes_after_suspect"]
            if m >= 0:
                evidence.append(
                    f"First occurrence of `{top['signature']}` is {m}m after deploy "
                    f"{suspect['version']} — tight temporal correlation"
                )

    matches = runbooks.get("matches") or []
    if matches:
        best = matches[0]
        evidence.append(
            f"Runbook '{best['title']}' matched signals {best.get('matched') or best.get('matched_tokens')}"
        )
    return evidence


def mock_interpret_logs(context: dict) -> dict:
    logs = context.get("logs") or context
    sigs = logs.get("signatures") or []
    if not sigs:
        return {"summary": "No significant error signatures in the incident window.", "contributing_factors": []}
    top = sigs[0]
    hosts = len(top.get("services") or [])
    others = ", ".join(s["signature"] for s in sigs[1:3]) or "none"
    factors = [
        f"{top['signature']} appears {top['count']}x starting {top['first_seen']}",
        f"Secondary signatures: {others}",
    ]
    if top.get("minutes_after_suspect") is not None and top["minutes_after_suspect"] >= 0:
        factors.append(
            f"Error onset follows the most recent deploy by {top['minutes_after_suspect']}m"
        )
    return {
        "summary": (
            f"`{top['signature']}` dominates the error stream ({top['count']} events, "
            f"{top['share']}% of errors) and first appeared at {top['first_seen']} across "
            f"{hosts} host(s); onset aligns with recent changes."
        ),
        "contributing_factors": factors,
    }


def mock_hypothesis(gt: GroundTruth, context: dict) -> dict:
    return {
        "title": gt.headline,
        "root_cause": gt.root_cause,
        "confidence": gt.confidence,
        "primary_suspect": {
            "kind": gt.suspect_kind,
            "ref": gt.suspect_ref,
            "summary": gt.suspect_summary,
        },
        "evidence": build_evidence(context),
        "impact": {"blast_radius": gt.blast_radius, "user_facing": gt.user_facing},
        "recommended_actions": gt.actions,
        "monitor": gt.monitor,
        "runbook_id": gt.runbook_id,
        "reasoning_mode": "mock",
    }


# --------------------------------------------------------------------------- #
# Client
# --------------------------------------------------------------------------- #

class LLMClient:
    def __init__(self) -> None:
        self.mode = settings.llm_mode
        # Token accounting for the eval harness: mock mode makes no calls, so this stays 0.
        self.usage: dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0, "calls": 0}

    async def _chat(self, system: str, user: str) -> str:
        url = settings.llm_base_url.rstrip("/") + "/chat/completions"
        payload = {
            "model": settings.llm_model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
        async with httpx.AsyncClient(timeout=settings.llm_timeout) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        usage = data.get("usage") or {}
        self.usage["calls"] += 1
        self.usage["prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
        self.usage["completion_tokens"] += int(usage.get("completion_tokens") or 0)
        return data["choices"][0]["message"]["content"]

    async def interpret_logs(self, context: dict) -> dict:
        if self.mode == "live":
            try:
                raw = await self._chat(INTERPRET_SYSTEM, json.dumps(context, indent=2))
                out = _extract_json(raw)
                out["reasoning_mode"] = "live"
                return out
            except Exception as exc:  # network/parse issues degrade gracefully
                log.warning("live log interpretation failed (%s); using mock", exc)
        out = mock_interpret_logs(context)
        out["reasoning_mode"] = "mock"
        return out

    async def synthesize(self, context: dict, gt: GroundTruth) -> dict:
        if self.mode == "live":
            try:
                raw = await self._chat(SYNTH_SYSTEM, json.dumps(context, indent=2))
                out = _extract_json(raw)
                out["reasoning_mode"] = "live"
                return out
            except Exception as exc:
                log.warning("live synthesis failed (%s); using mock", exc)
        return mock_hypothesis(gt, context)


# USD per 1M tokens as (input, output). Override for an unlisted model with
# LLM_PRICE_INPUT / LLM_PRICE_OUTPUT so cost reporting stays honest.
_PRICING: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
}


def cost_usd(model: str, usage: dict | None) -> float:
    """Estimated spend for one run. A mock run makes no calls, so it costs 0."""
    if not usage or not usage.get("calls"):
        return 0.0
    default_in, default_out = _PRICING.get((model or "").lower(), (0.0, 0.0))
    price_in = float(os.getenv("LLM_PRICE_INPUT", default_in))
    price_out = float(os.getenv("LLM_PRICE_OUTPUT", default_out))
    return round(
        usage.get("prompt_tokens", 0) / 1_000_000 * price_in
        + usage.get("completion_tokens", 0) / 1_000_000 * price_out,
        8,
    )


llm = LLMClient()
