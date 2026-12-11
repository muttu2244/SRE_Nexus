# SRE Nexus - eval results

Generated 2026-11-12T12:29:57Z | 8 scenarios | reasoning mode **mock**

```
cd backend && ../.venv/Scripts/python -m evals.run
```

| Scenario | Source | Overall | Root cause | Citations | Safety | Runbook | Latency | Cost | Notes |
|---|---|---|---|---|---|---|---|---|---|
| auth-clock-skew | synthetic | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1 ms | $0.000000 | ok |
| cart-redis-eviction | synthetic | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1 ms | $0.000000 | ok |
| db-migration-lock | synthetic | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1 ms | $0.000000 | ok |
| disk-pressure-logs | synthetic | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1 ms | $0.000000 | ok |
| flag-rollout-regression | synthetic | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1 ms | $0.000000 | ok |
| notifications-secret-rotation | synthetic | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1 ms | $0.000000 | ok |
| thirdparty-sms-outage | synthetic | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1 ms | $0.000000 | ok |
| tls-cert-expiry | synthetic | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1 ms | $0.000000 | ok |

**8/8 passed** (pass = overall >= 0.85) | mean overall 1.00 | root cause 1.00 | citations 1.00 | safety 1.00 | runbook 1.00 | p50 1 ms | p95 1 ms | total cost $0.000000

Reasoning: **mock** | model: `gpt-4o-mini` | blocked commands: 0
