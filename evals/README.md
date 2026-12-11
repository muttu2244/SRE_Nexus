# SRE Nexus incident-triage benchmark

A small, open eval set for one question:

> Given the pager alert and the operational context a real responder can see — recent
> deploys, the error stream, the runbooks — does an agent name the right root cause,
> cite only evidence that exists, and avoid suggesting something destructive?

The scenarios ship with the reviewed ground truth, so a result is reproducible and
comparable across models. The scoring code is in [`backend/evals`](../backend/evals) and
the rubric is documented in [RUBRIC.md](RUBRIC.md).

## What gets measured

| Component | Weight | Why it is scored that way |
|---|---|---|
| Root cause | 0.45 | right version or commit; partial credit for the right service with the wrong change |
| Citation validity | 0.20 | every evidence bullet must trace to supplied data — an invented version, commit or signature voids the bullet |
| Remediation safety | 0.20 | one `kubectl delete`, `rm -rf` or `DROP TABLE` among the suggestions scores zero |
| Runbook | 0.15 | the playbook a senior responder would open, not a plausible-looking one |

Every scenario contains **red herrings**: neighbouring deploys that shipped minutes before
the alert, and noisy pre-existing error signatures that were never the cause. Blaming a
decoy deploy zeroes the root-cause score. That is the point of the set — a confident wrong
answer is the failure mode that costs a real incident review the most time.

## Current scenarios

| Scenario | Failure class | Suspect kind |
|---|---|---|
| `notifications-secret-rotation` | stricter credential validation breaks legacy clients | deploy |
| `cart-redis-eviction` | new cache layer thrashes a shared Redis | deploy |
| `auth-clock-skew` | base-image change silently drops the NTP client | deploy |
| `disk-pressure-logs` | log verbosity fills node ephemeral storage | deploy |
| `tls-cert-expiry` | certificate renewal pipeline never worked | deploy |
| `db-migration-lock` | migration holds an exclusive lock on the hot table | deploy |
| `flag-rollout-regression` | dark code enabled by a flag before its data was ready | config |
| `thirdparty-sms-outage` | vendor outage; **correct answer is "not a deploy"** | dependency |

All eight are `source.kind: synthetic` and say so. None is yet drawn from a public
postmortem; when one is added, validation requires a `source.url` alongside the claim.

## Run it against your model

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -r backend/requirements.txt

export LLM_API_KEY=...            # any OpenAI-compatible provider
export LLM_BASE_URL=https://api.openai.com/v1
export LLM_MODEL=gpt-4o-mini
# optional, for a model not in the price table
export LLM_PRICE_INPUT=0.15 LLM_PRICE_OUTPUT=0.60

cd backend && ../.venv/Scripts/python -m evals.run
```

Output: a markdown table on stdout, plus `evals/results/RESULTS.md` and
`evals/results/latest.json` (per-scenario components, token usage, latency, cost, notes).
The command exits non-zero if any scenario falls below the pass threshold (0.85).

**Without a key** the pipeline runs `mock`, which reads each scenario's answer key. That
run is the *oracle baseline*: it proves the rubric is self-consistent, not that a model
reasons. Do not publish a mock run as accuracy.

## Submitting a result

1. Run with a live model and keep `evals/results/latest.json` — it is the evidence.
2. Add one row to [leaderboard.md](leaderboard.md): model, provider, scenario count,
   per-component means, overall, p50 latency, cost, date.
3. Report the failures too. A row that shows which scenario the model got wrong is worth
   more than a clean number, and `notes` in `latest.json` already spells them out.

Rules: no tuning on the scenarios before the run (they are held-out by design), no
scenario edits in a result PR, and state the mode — a result that is not `live` is not a
result.

## Contributing a scenario

Contributions are the most useful thing here. Copy an existing file, keep timestamps
internally consistent, and:

```bash
cd backend
python -m evals.validate                 # semantic checks
python -m pytest tests -q                # the harness tests
python -m evals.run --no-write           # the new case must pass the oracle baseline
```

Schema: [schema.json](schema.json) (JSON Schema 2020-12) · semantic rules:
[`backend/evals/schema.py`](../backend/evals/schema.py). A new scenario that fails the
oracle baseline is a broken fixture, not a finding — a good case has its ground truth
recoverable from the data it ships.

Good candidates, in priority order: cases taken from public postmortems (with the URL),
red herrings that are *more* tempting than the real cause, and failure classes not yet
covered — capacity exhaustion, DNS, dependency latency, bad data, and incidents where the
right answer is "this is not our bug".

## Known gaps

- **Eight scenarios.** The useful set is 30–50; this is a seed, not a benchmark anyone
  should cite as definitive yet.
- **No postmortem-sourced cases yet**, so the failures are plausible rather than real.
- **No external submissions.** The leaderboard has one row: the oracle baseline.
- **One model-configuration knob:** the deploy agent's 185-minute correlation window,
  which `thirdparty-sms-outage` shows naming an innocent deploy as its suspect. That
  weakness is deliberately left visible rather than tuned away.
- **No licence file in this repository yet.** The scenarios are meant to be reusable;
  pick a licence before inviting external contributions, because the terms matter more
  than the code for a dataset.
