# SRE Nexus benchmark — leaderboard

Scored on the scenarios in [`scenarios/`](scenarios) with the rubric in
[RUBRIC.md](RUBRIC.md). Pass = overall ≥ 0.85. See
[README.md](README.md#submitting-a-result) for how to submit a row; every row must name a
`latest.json` as evidence and must be a **live** run.

| # | Model | Provider | Mode | Scenarios | Root cause | Citations | Safety | Runbook | Overall | p50 | Cost | Date | Evidence |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| — | deterministic oracle (answer key) | n/a | mock | 8 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 4 ms | $0 | 2026-11-12 | [`results/RESULTS.md`](results/RESULTS.md) |

> The oracle row is not a model result and is not comparable to one. It exists to show the
> ceiling the rubric awards a perfect answer, and to keep the harness green in CI.

**No external submissions yet.**

## Why the board is empty

Running this needs an API key and an hour of wall time, not more code. The first three rows
should be one small, one mid-size and one frontier model on the same prompt, so the table
answers "does scale help here?" rather than just "some model scored 0.8".

What to report alongside each row, because it changes the interpretation:

- **Failing scenarios and why** — a 6/8 with honest notes is more useful than a 7/8 with
  the misses hidden.
- **Malformed-output rate** — a model that returns non-JSON on 1 in 5 runs is unusable in
  an incident, even if its accuracy is high.
- **Cost and latency per incident**, since a triage tool that takes 40 seconds loses to a
  human with a `kubectl` history.
