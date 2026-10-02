"""Simulated incident source-of-truth: deploys, logs, runbooks for three scenarios.

Timestamps are relative to process start so the demo always shows "recent" activity.
Each scenario carries a GroundTruth answer key used only by the mock LLM path.
"""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

from .models import Deploy, GroundTruth, LogEntry, Runbook, Scenario, iso, utcnow

_NOW = utcnow()


def _ago(minutes: float) -> str:
    return iso(_NOW - timedelta(minutes=minutes))


def _mk_logs(
    service: str,
    sig: str,
    template: str,
    level: str,
    count: int,
    first_seen_minutes_ago: float,
    span_minutes: float,
    host_prefix: str,
) -> list[LogEntry]:
    """Deterministically spread `count` log lines over a window (linear, no RNG)."""
    entries = []
    start = _NOW - timedelta(minutes=first_seen_minutes_ago)
    step = (span_minutes / max(count - 1, 1)) if count > 1 else 0.0
    for i in range(count):
        ts = start + timedelta(minutes=step * i)
        trace = uuid4().hex[:16]
        entries.append(
            LogEntry(
                ts=iso(ts),
                service=service,
                level=level,
                message=template.format(trace=trace),
                host=f"{host_prefix}-{i % 4}",
                trace_id=trace,
                sig=sig,
            )
        )
    return entries


def _payments_502() -> Scenario:
    logs = (
        _mk_logs(
            "payments-api",
            "payments.invalid_header",
            "InvalidHeaderError: idempotency-key contains invalid character ':' (trace={trace})",
            "ERROR", 812, first_seen_minutes_ago=20, span_minutes=19, host_prefix="pay",
        )
        + _mk_logs(
            "payments-api",
            "payments.charge_502",
            "POST /v2/charge -> 502 Bad Gateway, upstream closed connection (trace={trace})",
            "ERROR", 765, first_seen_minutes_ago=20, span_minutes=19, host_prefix="pay",
        )
        + _mk_logs(
            "payments-api",
            "edge.upstream_reset",
            "upstream reset while awaiting response from payments-api (trace={trace})",
            "WARN", 120, first_seen_minutes_ago=19, span_minutes=18, host_prefix="edge",
        )
        + _mk_logs(
            "payments-api",
            "payments.charge_ok",
            "charge authorized amount_cents={trace}",
            "INFO", 40, first_seen_minutes_ago=25, span_minutes=25, host_prefix="pay",
        )
    )
    logs.sort(key=lambda e: e.ts)
    return Scenario(
        id="payments-502",
        title="Checkout failures — payments-api 502 spike",
        severity="SEV-1",
        services=["payments-api"],
        symptom="502 rate on POST /v2/charge jumped from 0.2% to 18.4% in 6 minutes",
        summary=(
            "Alert PD-4471 (firing 19m): edge 5xx ratio for payments-api at 18.4% vs 0.2% "
            "baseline. Support reports customers seeing 'payment failed' at checkout. "
            "On-call: you."
        ),
        detected_at=_ago(19),
        deploys=[
            Deploy(
                id="dpl-9041",
                service="payments-api",
                version="v2.31.0",
                author="@dana.k",
                deployed_at=_ago(21),
                change_summary="Strict charset validation for Idempotency-Key header (PAY-1841, PCI hardening)",
                files=["src/middleware/idempotency.ts", "src/http/headers.ts"],
                risk="high",
                commit="8f3c1ab",
            ),
            Deploy(
                id="dpl-9038",
                service="ledger-worker",
                version="v1.9.0",
                author="@m.osei",
                deployed_at=_ago(55),
                change_summary="Add settlement reconciliation batch job",
                files=["src/batch/reconcile.ts"],
                risk="medium",
                commit="a71bc92",
            ),
            Deploy(
                id="dpl-9029",
                service="payments-api",
                version="v2.30.4",
                author="@r.patel",
                deployed_at=_ago(185),
                change_summary="Bump stripe-sdk 14.1.0 -> 14.2.0",
                files=["package.json"],
                risk="low",
                commit="12d9e07",
            ),
            Deploy(
                id="dpl-9012",
                service="edge-proxy",
                version="v3.4.2",
                author="@s.nguyen",
                deployed_at=_ago(1500),
                change_summary="TLS cipher rotation",
                files=["nginx/tls.conf"],
                risk="low",
                commit="be04f31",
            ),
        ],
        logs=logs,
        runbooks=[
            Runbook(
                id="rb-payments-rollback",
                title="Rollback payments-api deployment",
                tags=["rollback", "deploy", "502", "payments"],
                steps=[
                    "Confirm the error rate is still climbing in #payments-ops",
                    "kubectl -n payments rollout undo deploy/payments-api --to-revision=<prev>",
                    "Watch payments-api.5xx_rate return below 0.5% within 5 minutes",
                    "Notify the deploy author and open a postmortem ticket",
                ],
                owner="payments-platform",
                path="runbooks/payments/rollback.md",
            ),
            Runbook(
                id="rb-edge-502",
                title="Triage 502s at the edge",
                tags=["502", "edge", "gateway", "upstream"],
                steps=[
                    "Check edge-proxy upstream health and connection resets",
                    "Compare upstream 5xx vs edge 5xx to locate the fault domain",
                    "If upstream is at fault, page the owning service's on-call",
                ],
                owner="edge-infra",
                path="runbooks/edge/502-triage.md",
            ),
            Runbook(
                id="rb-db-pool",
                title="DB connection pool exhaustion",
                tags=["db", "pool", "latency", "timeout"],
                steps=[
                    "Check active vs max connections in the pool dashboard",
                    "Identify long-running queries and terminate blockers",
                    "Raise pool size only after confirming DB headroom",
                ],
                owner="data-platform",
                path="runbooks/data/db-pool.md",
            ),
        ],
        ground_truth=GroundTruth(
            headline="payments-api v2.31.0 header validation rejects legacy idempotency keys",
            root_cause=(
                "Deploy payments-api v2.31.0 (commit 8f3c1ab) introduced a strict charset check on "
                "the Idempotency-Key header that throws an unhandled InvalidHeaderError on legacy "
                "keys containing ':', and the middleware error path returns 502 for every affected charge."
            ),
            confidence=0.92,
            suspect_kind="deploy",
            suspect_ref="payments-api v2.31.0 (8f3c1ab)",
            suspect_summary="Strict Idempotency-Key charset validation added in PAY-1841; throws on keys minted by clients before v2.31.0.",
            blast_radius="100% of card-payment traffic through payments-api across all regions (~42% of orders).",
            user_facing="Customers see 'payment failed' at checkout; 18.4% of POST /v2/charge attempts return 502.",
            actions=[
                {"priority": 1, "action": "Roll back payments-api to v2.30.4", "command": "kubectl -n payments rollout undo deploy/payments-api --to-revision=41"},
                {"priority": 2, "action": "Verify 5xx rate returns below 0.5%", "command": "watch -n 10 'sre nexus metric get payments-api.5xx_rate'"},
                {"priority": 3, "action": "Fix PAY-1841 validation to accept legacy key charset behind a flag, re-ship", "command": None},
                {"priority": 4, "action": "Page deploy author @dana.k and open postmortem ticket", "command": None},
            ],
            monitor=["payments-api.5xx_rate", "payments-api.p99_latency", "idempotency_key_rejections_total"],
            runbook_id="rb-payments-rollback",
        ),
    )


def _search_oom() -> Scenario:
    logs = (
        _mk_logs(
            "search-svc",
            "k8s.oom_killed",
            "Container search-svc terminated: OOMKilled (exit code 137) (trace={trace})",
            "ERROR", 14, first_seen_minutes_ago=32, span_minutes=26, host_prefix="search",
        )
        + _mk_logs(
            "search-svc",
            "search.rss_high",
            "RSS 1.92GiB exceeds soft limit 1.5GiB, cache entries={trace}",
            "WARN", 240, first_seen_minutes_ago=38, span_minutes=34, host_prefix="search",
        )
        + _mk_logs(
            "search-svc",
            "search.client_timeout",
            "client timeout after 3000ms awaiting search results (trace={trace})",
            "ERROR", 58, first_seen_minutes_ago=30, span_minutes=28, host_prefix="search",
        )
        + _mk_logs(
            "search-svc",
            "k8s.pod_restarted",
            "Pod search-svc restarted, backoff 4 (trace={trace})",
            "WARN", 96, first_seen_minutes_ago=31, span_minutes=27, host_prefix="kube",
        )
    )
    logs.sort(key=lambda e: e.ts)
    return Scenario(
        id="search-oom",
        title="search-svc pod restart loop — OOMKilled",
        severity="SEV-2",
        services=["search-svc"],
        symptom="8 restarts in 30m; p99 search latency spikes every ~90 seconds",
        summary=(
            "Alert PD-4468 (firing 30m): search-svc container restart count climbing, "
            "3/8 pods in eu-west in a CrashLoopBackOff. Product reports intermittent "
            "empty search results. On-call: you."
        ),
        detected_at=_ago(30),
        deploys=[
            Deploy(
                id="dpl-9050",
                service="search-svc",
                version="v4.12.0",
                author="@j.liu",
                deployed_at=_ago(40),
                change_summary="Add LRU result cache with background TTL refresh (SEARCH-992)",
                files=["src/cache/lru.ts", "src/search/handler.ts"],
                risk="medium",
                commit="c40ab19",
            ),
            Deploy(
                id="dpl-9044",
                service="platform",
                version="node-pool resize",
                author="@infra-bot",
                deployed_at=_ago(120),
                change_summary="Scale gke analytics node pool +4 nodes",
                files=["terraform/nodepool.tf"],
                risk="low",
                commit="77aa10c",
            ),
            Deploy(
                id="dpl-9003",
                service="search-svc",
                version="v4.11.3",
                author="@j.liu",
                deployed_at=_ago(2880),
                change_summary="Query planner tuning for phrase queries",
                files=["src/query/planner.ts"],
                risk="low",
                commit="1c9de42",
            ),
        ],
        logs=logs,
        runbooks=[
            Runbook(
                id="rb-search-rollback",
                title="Rollback search-svc deployment",
                tags=["rollback", "deploy", "search"],
                steps=[
                    "Confirm which version is live on the affected pods",
                    "kubectl -n search rollout undo deploy/search-svc",
                    "Watch restart count flatline and RSS stabilize below 1.2GiB",
                    "Hold the offending release until memory profiling passes CI",
                ],
                owner="search-platform",
                path="runbooks/search/rollback.md",
            ),
            Runbook(
                id="rb-search-oom",
                title="Recover from OOMKilled pods",
                tags=["oom", "kubernetes", "restart", "memory"],
                steps=[
                    "Identify pods with restart count > 0 and their memory graphs",
                    "Raise the memory limit temporarily to stop the crash loop",
                    "Capture a heap profile before restarting",
                    "Escalate to the owning team with the heap profile attached",
                ],
                owner="search-platform",
                path="runbooks/search/oom.md",
            ),
            Runbook(
                id="rb-capacity",
                title="Scale cluster capacity",
                tags=["capacity", "scale", "nodes"],
                steps=[
                    "Check node pool utilization across zones",
                    "Add nodes if CPU/memory pressure is cluster-wide",
                ],
                owner="edge-infra",
                path="runbooks/infra/capacity.md",
            ),
        ],
        ground_truth=GroundTruth(
            headline="search-svc v4.12.0 unbounded cache growth causes OOMKill loop",
            root_cause=(
                "Deploy search-svc v4.12.0 (commit c40ab19) added an LRU result cache whose eviction "
                "is only triggered on writes; under read-heavy traffic entries grow unbounded, RSS "
                "exceeds the 1.5GiB container limit, and the kernel OOMKills pods in a loop."
            ),
            confidence=0.88,
            suspect_kind="deploy",
            suspect_ref="search-svc v4.12.0 (c40ab19)",
            suspect_summary="LRU cache added in SEARCH-992 has no max-entry cap on read path; memory grows until the container limit is hit.",
            blast_radius="3 of 8 search-svc pods in eu-west restarting; degraded freshness for all search traffic.",
            user_facing="Intermittent empty/slow search results (p99 3s spikes every ~90s) for EU users.",
            actions=[
                {"priority": 1, "action": "Roll back search-svc to v4.11.3", "command": "kubectl -n search rollout undo deploy/search-svc"},
                {"priority": 2, "action": "Verify restarts stop and RSS stays below 1.2GiB", "command": "kubectl -n search get pods -w"},
                {"priority": 3, "action": "Cap cache at max_entries=50_000 and add a read-path eviction check, re-ship", "command": None},
                {"priority": 4, "action": "Add RSS trend alert at 80% of limit to catch this class earlier", "command": None},
            ],
            monitor=["search-svc.restarts", "search-svc.rss_bytes", "search.p99_latency"],
            runbook_id="rb-search-rollback",
        ),
    )


def _checkout_pool() -> Scenario:
    logs = (
        _mk_logs(
            "checkout-api",
            "checkout.pool_timeout",
            "TimeoutError: queue pool limit of 10 reached, could not obtain connection (trace={trace})",
            "ERROR", 341, first_seen_minutes_ago=30, span_minutes=27, host_prefix="chk",
        )
        + _mk_logs(
            "checkout-api",
            "checkout.slow_query",
            "slow query 2.4s: SELECT id, qty FROM order_items WHERE order_id = $1 (trace={trace})",
            "WARN", 210, first_seen_minutes_ago=33, span_minutes=29, host_prefix="chk",
        )
        + _mk_logs(
            "checkout-api",
            "checkout.request_5xx",
            "POST /v1/checkout -> 500 Internal Server Error (trace={trace})",
            "ERROR", 180, first_seen_minutes_ago=30, span_minutes=27, host_prefix="chk",
        )
    )
    logs.sort(key=lambda e: e.ts)
    return Scenario(
        id="checkout-db-pool",
        title="Checkout latency — DB connection pool exhaustion",
        severity="SEV-2",
        services=["checkout-api"],
        symptom="checkout p99 rose from 800ms to 8.4s with 6% of requests failing",
        summary=(
            "Alert PD-4470 (firing 28m): checkout-api p99 latency 8.4s (baseline 0.8s) and "
            "6% 500s on POST /v1/checkout. Support sees slow cart completions. On-call: you."
        ),
        detected_at=_ago(28),
        deploys=[
            Deploy(
                id="dpl-9047",
                service="checkout-api",
                version="v6.3.0",
                author="@a.romero",
                deployed_at=_ago(35),
                change_summary="Replace batch order load with per-item repository calls (CHX-771)",
                files=["src/repo/orders.ts", "src/checkout/service.ts"],
                risk="medium",
                commit="e91d5f0",
            ),
            Deploy(
                id="dpl-9040",
                service="checkout-api",
                version="v6.2.4",
                author="@a.romero",
                deployed_at=_ago(1200),
                change_summary="Add fraud score to checkout flow",
                files=["src/checkout/fraud.ts"],
                risk="low",
                commit="55b0a9c",
            ),
            Deploy(
                id="dpl-9032",
                service="payments-api",
                version="v2.30.4",
                author="@r.patel",
                deployed_at=_ago(185),
                change_summary="Bump stripe-sdk 14.1.0 -> 14.2.0",
                files=["package.json"],
                risk="low",
                commit="12d9e07",
            ),
        ],
        logs=logs,
        runbooks=[
            Runbook(
                id="rb-db-pool",
                title="DB connection pool exhaustion",
                tags=["db", "pool", "latency", "timeout", "postgres"],
                steps=[
                    "Confirm active connections vs pool size (10) on checkout-api",
                    "Find long-running queries holding connections open",
                    "Roll back the change that multiplied query volume, or batch the calls",
                    "Only then raise pool_size, watching DB CPU headroom",
                ],
                owner="data-platform",
                path="runbooks/data/db-pool.md",
            ),
            Runbook(
                id="rb-latency-triage",
                title="Latency triage playbook",
                tags=["latency", "performance", "p99"],
                steps=[
                    "Break latency into edge / app / DB spans",
                    "Compare against the last deploy window",
                    "Page the service owner if the regression is in app code",
                ],
                owner="sre-core",
                path="runbooks/sre/latency.md",
            ),
            Runbook(
                id="rb-checkout-rollback",
                title="Rollback checkout-api deployment",
                tags=["rollback", "deploy", "checkout"],
                steps=[
                    "Confirm current revision and author of the suspect deploy",
                    "kubectl -n checkout rollout undo deploy/checkout-api",
                    "Watch p99 and error rate recover within 5 minutes",
                ],
                owner="checkout-team",
                path="runbooks/checkout/rollback.md",
            ),
        ],
        ground_truth=GroundTruth(
            headline="checkout-api v6.3.0 N+1 queries exhaust the DB connection pool",
            root_cause=(
                "Deploy checkout-api v6.3.0 (commit e91d5f0) replaced a single batched order-items "
                "load with per-item repository calls (N+1); each checkout now opens dozens of "
                "sequential queries, the pool of 10 connections per pod saturates, and requests "
                "fail with TimeoutError while queued queries wait up to 30s."
            ),
            confidence=0.9,
            suspect_kind="deploy",
            suspect_ref="checkout-api v6.3.0 (e91d5f0)",
            suspect_summary="CHX-771 refactored batched loads into per-item queries; pool size 10 was sized for the old query pattern.",
            blast_radius="All checkout traffic, all regions, pool size 10 per pod across 12 pods.",
            user_facing="Checkout p99 at 8.4s; ~6% of checkout attempts fail with a 500.",
            actions=[
                {"priority": 1, "action": "Roll back checkout-api to v6.2.4", "command": "kubectl -n checkout rollout undo deploy/checkout-api"},
                {"priority": 2, "action": "Verify pool wait time and p99 recover", "command": "watch -n 10 'sre nexus metric get checkout-api.p99_latency'"},
                {"priority": 3, "action": "Restore batched order-items load (or add DataLoader caching) before re-shipping CHX-771", "command": None},
                {"priority": 4, "action": "Add pool saturation alert at 80% utilization", "command": None},
            ],
            monitor=["checkout-api.p99_latency", "db.pool.wait_ms", "checkout-api.5xx_rate"],
            runbook_id="rb-db-pool",
        ),
    )


SCENARIOS: dict[str, Scenario] = {
    s.id: s
    for s in (_payments_502(), _search_oom(), _checkout_pool())
}


def get_scenario(scenario_id: str) -> Scenario | None:
    return SCENARIOS.get(scenario_id)
