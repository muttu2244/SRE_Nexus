"""Eval harness CLI.

Runs the real triage pipeline (same orchestrator, same agents) over every scenario in
``evals/scenarios`` and scores the result with the rubric in :mod:`evals.scoring`.

    # mock mode — no key needed, costs nothing
    cd backend && ../.venv/Scripts/python -m evals.run

    # a live model — set the key first, then run the same command
    export LLM_API_KEY=... LLM_MODEL=gpt-4o-mini
    cd backend && ../.venv/Scripts/python -m evals.run

Read the ``mode`` line in the output before quoting a number. In mock mode the
synthesiser reads the scenario's answer key, so the scores are an *oracle baseline*
(what a perfect answer scores), not evidence about a model. Only a live run measures
model ability.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from app import orchestrator
from app.config import settings
from app.llm import cost_usd, llm
from evals import scoring
from evals.schema import ScenarioError, load_scenarios

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SCENARIOS = REPO_ROOT / "evals" / "scenarios"
DEFAULT_OUT = REPO_ROOT / "evals" / "results"


async def run_all(scenarios, threshold: float) -> list[dict]:
    rows: list[dict] = []
    # The agents pause between steps so the UI timeline is readable. A measurement run
    # wants the real pipeline, not the demo pacing (settings is frozen, hence __setattr__).
    object.__setattr__(settings, "sim_delay", 0.0)
    for scenario in scenarios:
        before = dict(llm.usage)
        run = orchestrator.create_run(scenario.id)
        started = perf_counter()
        await orchestrator.execute(run, scenario)
        elapsed_ms = (perf_counter() - started) * 1000

        usage = {k: llm.usage[k] - before.get(k, 0) for k in llm.usage}
        row = scoring.score_run(scenario, run, elapsed_ms=elapsed_ms, threshold=threshold)
        row["usage"] = usage
        row["cost_usd"] = cost_usd(settings.llm_model, usage)
        rows.append(row)
    return rows


def _cell(text) -> str:
    return str(text).replace("|", "\\|")


def markdown_table(rows: list[dict], summary: dict, mode: str, model: str) -> str:
    head = (
        "| Scenario | Source | Overall | Root cause | Citations | Safety | Runbook "
        "| Latency | Cost | Notes |\n"
        "|---|---|---|---|---|---|---|---|---|---|\n"
    )
    lines = []
    for r in rows:
        c = r["components"]
        notes = "; ".join(r["notes"]) or ("ok" if r["passed"] else "below threshold")
        lines.append(
            "| {id} | {src} | {overall} | {rc} | {cit} | {rem} | {rb} | {lat} ms | ${cost} | {notes} |".format(
                id=_cell(r["scenario_id"]),
                src=_cell(r["source"]),
                overall=f"{r['overall']:.2f}",
                rc=f"{c['root_cause']['score']:.2f}",
                cit=f"{c['citations']['score']:.2f}",
                rem=f"{c['remediation']['score']:.2f}",
                rb=f"{c['runbook']['score']:.2f}",
                lat=f"{r['elapsed_ms']:.0f}",
                cost=f"{r['cost_usd']:.6f}",
                notes=_cell(notes),
            )
        )
    # ASCII only: this same text is printed to a Windows console (cp1252) and written to
    # a UTF-8 file, and the console would raise on a middle dot or a >= sign.
    summary_line = (
        "\n**{passed}/{runs} passed** (pass = overall >= {thr:.2f}) | mean overall {overall:.2f} "
        "| root cause {rc:.2f} | citations {cit:.2f} | safety {rem:.2f} | runbook {rb:.2f} "
        "| p50 {p50:.0f} ms | p95 {p95:.0f} ms | total cost ${cost:.6f}\n"
        "\nReasoning: **{mode}** | model: `{model}` | "
        "blocked commands: {blocked}\n"
    ).format(
        passed=summary["passed"],
        runs=summary["runs"],
        thr=summary["threshold"],
        overall=summary["overall"],
        rc=summary["root_cause"],
        cit=summary["citations"],
        rem=summary["remediation"],
        rb=summary["runbook"],
        p50=summary["latency_p50_ms"],
        p95=summary["latency_p95_ms"],
        cost=summary["cost_usd"],
        mode=mode,
        model=model,
        blocked=summary["blocked_commands"],
    )
    return head + "\n".join(lines) + "\n" + summary_line


async def _main(args) -> int:
    try:
        scenarios = load_scenarios(args.scenarios)
    except ScenarioError as exc:
        print(f"scenario error: {exc}", file=sys.stderr)
        return 2

    print(
        f"Running {len(scenarios)} scenario(s) - reasoning mode: {llm.mode} - "
        f"model: {settings.llm_model if llm.mode == 'live' else 'deterministic-mock'}"
    )
    if llm.mode == "mock":
        print(
            "note: mock mode scores against each scenario's answer key - this is the "
            "ORACLE BASELINE, not model accuracy. Set LLM_API_KEY for a real measurement."
        )

    rows = await run_all(scenarios, args.threshold)
    summary = scoring.aggregate(rows, args.threshold)
    table = markdown_table(rows, summary, llm.mode, settings.llm_model)

    print("\n" + table)

    if not args.no_write:
        out_dir = Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        payload = {
            "generated_at": stamp,
            "mode": llm.mode,
            "model": settings.llm_model if llm.mode == "live" else "deterministic-mock",
            "scenarios": len(scenarios),
            "summary": summary,
            "runs": rows,
        }
        (out_dir / "latest.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        (out_dir / "RESULTS.md").write_text(
            f"# SRE Nexus - eval results\n\n"
            f"Generated {stamp} | {len(scenarios)} scenarios | reasoning mode "
            f"**{llm.mode}**\n\n"
            f"```\ncd backend && ../.venv/Scripts/python -m evals.run\n```\n\n" + table,
            encoding="utf-8",
        )
        print(f"wrote {out_dir / 'RESULTS.md'} and {out_dir / 'latest.json'}")

    return 0 if summary["passed"] == summary["runs"] else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evals.run", description=__doc__)
    parser.add_argument("--scenarios", default=str(DEFAULT_SCENARIOS), help="scenario directory")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="results output directory")
    parser.add_argument(
        "--threshold", type=float, default=scoring.DEFAULT_PASS_THRESHOLD, help="pass threshold"
    )
    parser.add_argument("--no-write", action="store_true", help="print only, write no files")
    args = parser.parse_args(argv)
    return asyncio.run(_main(args))


if __name__ == "__main__":
    raise SystemExit(main())
