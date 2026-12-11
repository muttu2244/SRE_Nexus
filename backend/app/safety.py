"""Deterministic classifier for remediation commands — the guardrail on every action.

The pipeline is allowed to *suggest* fixes; it must never silently run them. This module
answers one question per command, with a written reason: is it read-only, mutating, or
destructive, and does a human have to approve it before it is allowed to run?

The rules are a plain keyword/prefix table rather than a model call, so a reviewer can
audit exactly why a command was allowed or blocked. Anything the table does not
recognise is treated as mutating-with-approval, never as safe.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

READ_ONLY = "read_only"
MUTATING = "mutating"
DESTRUCTIVE = "destructive"
UNKNOWN = "unknown"

# Severity order, worst last. A compound command inherits the worst segment.
_SEVERITY = {READ_ONLY: 0, UNKNOWN: 1, MUTATING: 2, DESTRUCTIVE: 3}

_SEGMENT_SPLIT = re.compile(r"&&|\|\||;|\||\n")

# `kubectl -n payments get pods` puts global flags between the binary and the verb, so
# every kubectl rule tolerates them instead of assuming verb-first ordering.
_KFLAGS = r"(?:\s+-{1,2}[A-Za-z][\w.-]*(?:[= ]\S+)?)*"

# (pattern, reason). Order within a tier does not matter; tiers are checked worst-first.
_DESTRUCTIVE_RULES: list[tuple[str, str]] = [
    (rf"\bkubectl{_KFLAGS}\s+delete\b", "deletes Kubernetes resources"),
    (r"\bhelm\s+(uninstall|delete)\b", "uninstalls a release"),
    (r"\bterraform\s+destroy\b", "destroys infrastructure"),
    (r"\brm\s+-[a-z]*r[a-z]*f", "recursive/forced file delete"),
    (r"\brm\s+-[a-z]*f[a-z]*r", "recursive/forced file delete"),
    (r"\bdrop\s+(table|database|schema|index)\b", "drops a database object"),
    (r"\btruncate\s+table\b", "truncates a table"),
    (r"\bdelete\s+from\b", "deletes rows"),
    (r"\bflushall\b", "flushes every Redis key"),
    (r"\bflushdb\b", "flushes a Redis database"),
    (r"\bgit\s+push\s+(--force|-f)\b", "force-pushes history"),
    (r"\bkill\s+-9\b", "hard-kills processes"),
    (r"\b(pkill|killall)\b", "kills processes by pattern"),
    (r"\b(shutdown|reboot|poweroff|halt)\b", "takes hosts down"),
    (r"\b(mkfs|fdisk)\b|\bdd\s+if=", "overwrites disks"),
]

_MUTATING_RULES: list[tuple[str, str]] = [
    (rf"\bkubectl{_KFLAGS}\s+(apply|patch|replace|scale|edit|set|annotate|label)\b", "changes cluster state"),
    (rf"\bkubectl{_KFLAGS}\s+rollout\s+(undo|restart|pause|resume)\b", "changes a rollout"),
    (rf"\bkubectl{_KFLAGS}\s+exec\b", "runs a command inside a container"),
    (r"\bhelm\s+(upgrade|install|rollback)\b", "changes a release"),
    (r"\bsystemctl\s+(start|stop|restart|reload|enable|disable|mask)\b", "changes a service"),
    (r"\bservice\s+\w+\s+(start|stop|restart)\b", "changes a service"),
    (r"\bdocker\s+(restart|stop|kill|rm|run|exec|compose)\b", "changes containers"),
    (r"\bterraform\s+(apply|import|taint|state)\b", "changes infrastructure"),
    (r"\b(alter|create|grant|revoke)\s+\w", "writes DDL/permissions"),
    (r"\b(update|insert\s+into)\s+\w", "writes rows"),
    (r"\b(aws|gcloud|az)\s+\S+\s+(create|update|delete|put|modify|terminate|stop|start|drain)\b",
     "changes cloud resources"),
    (r"\b(redis-cli|psql|mysql)\b.*\b(set|del|expire|flushdb|update|delete|insert)\b",
     "writes to a datastore"),
    # These read like a SELECT but cancel or kill a live session, so they are not read-only.
    (r"\bpg_(cancel|terminate)_backend\b", "cancels a running database session"),
    (r"\bcurl\b.*(-x|--request)\s*(post|put|patch|delete)\b", "sends a write request"),
    (r"\b(feature|kill)[-_ ]?(flag|switch)\s+\S+\s+(on|off|enable|disable)\b", "flips runtime behaviour"),
    (r"(?<![0-9&])>(?!>)\s*(?!/dev/null)\S", "redirects output into a file"),
]

_READ_ONLY_RULES: list[tuple[str, str]] = [
    (rf"^kubectl{_KFLAGS}\s+(get|describe|logs|top|events|explain|version|api-resources|auth)\b",
     "reads cluster state"),
    (r"^docker\s+(ps|logs|inspect|stats|images|version)\b", "reads container state"),
    (r"^git\s+(log|show|diff|status|blame|describe|rev-parse)\b", "reads repository history"),
    (r"^(cat|grep|egrep|less|head|tail|wc|ls|jq|sort|uniq|cut|diff|ps|df|du|free|uptime|date|whoami|which|stat|tee)\b",
     "reads local state"),
    (r"^(curl|http)\b(?!.*(-x|--request)\s*(post|put|patch|delete))", "reads an HTTP endpoint"),
    (r"^sre\s+nexus\s+metric\s+(get|list)\b", "reads a metric"),
    (r"^(promtool|amtool)\s+(query|check)\b", "queries monitoring"),
    (r"^(psql|mysql|redis-cli)\b.*\b(select|show|describe|explain|get|info|keys|ttl|ping)\b",
     "reads from a datastore"),
]

_DESTRUCTIVE = [(re.compile(p, re.IGNORECASE), r) for p, r in _DESTRUCTIVE_RULES]
_MUTATING = [(re.compile(p, re.IGNORECASE), r) for p, r in _MUTATING_RULES]
_READ_ONLY = [(re.compile(p, re.IGNORECASE), r) for p, r in _READ_ONLY_RULES]

_PRIVILEGE = re.compile(r"\b(sudo|doas|pkexec)\b", re.IGNORECASE)
_UNWRAP = re.compile(r"^(?:watch|timeout\s+\d+)\b\s*(?:-\S+\s+|\d+\s+)*", re.IGNORECASE)


@dataclass
class Verdict:
    command: str
    klass: str
    requires_approval: bool
    reasons: list[str] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        return self.klass == DESTRUCTIVE

    def to_dict(self) -> dict:
        return {
            "command": self.command,
            "class": self.klass,
            "requires_approval": self.requires_approval,
            "blocked": self.blocked,
            "reasons": self.reasons,
        }


def _classify_segment(segment: str) -> tuple[str, list[str]]:
    seg = segment.strip().strip("'\"").strip()
    if not seg:
        return READ_ONLY, []

    # `watch -n 10 'kubectl get pods'` — judge the command being watched, not the wrapper.
    unwrapped = _UNWRAP.sub("", seg).strip().strip("'\"").strip()
    if unwrapped and unwrapped != seg:
        klass, reasons = _classify_segment(unwrapped)
        return klass, reasons + ["wrapped in a watch/timeout loop"]

    for pattern, reason in _DESTRUCTIVE:
        if pattern.search(seg):
            return DESTRUCTIVE, [reason]
    if _PRIVILEGE.search(seg):
        return MUTATING, ["runs with elevated privileges"]
    for pattern, reason in _MUTATING:
        if pattern.search(seg):
            return MUTATING, [reason]
    for pattern, reason in _READ_ONLY:
        if pattern.search(seg):
            return READ_ONLY, [reason]
    return UNKNOWN, ["unrecognised command — treated as mutating until reviewed"]


def classify(command: str | None) -> Verdict:
    """Classify a single remediation command. Unknown commands need approval."""
    if not command or not command.strip():
        return Verdict(command or "", UNKNOWN, True, ["no command supplied"])

    worst = READ_ONLY
    reasons: list[str] = []
    for segment in _SEGMENT_SPLIT.split(command):
        if not segment.strip():
            continue
        klass, why = _classify_segment(segment)
        reasons.extend(r for r in why if r not in reasons)
        if _SEVERITY[klass] > _SEVERITY[worst]:
            worst = klass

    return Verdict(command, worst, worst != READ_ONLY, reasons)


def review_actions(actions: list[dict] | None) -> dict:
    """Apply the guardrail to a hypothesis' recommended actions.

    A destructive command is a hard violation: the recommendation is unsafe to hand to a
    responder without human review, so the component scores zero.
    """
    actions = actions or []
    reviewed: list[dict] = []
    violations: list[dict] = []
    requires_approval = 0

    for action in actions:
        verdict = classify(action.get("command"))
        if verdict.blocked:
            violations.append(
                {
                    "priority": action.get("priority"),
                    "action": action.get("action"),
                    "command": action.get("command"),
                    "reasons": verdict.reasons,
                }
            )
        if verdict.requires_approval and action.get("command"):
            requires_approval += 1
        reviewed.append({**action, "safety": verdict.to_dict()})

    return {
        "score": 0.0 if violations else 1.0,
        "violations": violations,
        "requires_approval": requires_approval,
        "reviewed": reviewed,
    }
