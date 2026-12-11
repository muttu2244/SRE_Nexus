"""Core data models for SRE Nexus."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.isoformat()


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)


@dataclass
class Deploy:
    id: str
    service: str
    version: str
    author: str
    deployed_at: str
    change_summary: str
    files: list[str]
    risk: str
    commit: str


@dataclass
class LogEntry:
    ts: str
    service: str
    level: str
    message: str
    host: str
    trace_id: str
    sig: str  # pattern id, the way modern log tooling clusters messages


@dataclass
class Runbook:
    id: str
    title: str
    tags: list[str]
    steps: list[str]
    owner: str
    path: str


@dataclass
class GroundTruth:
    """Canned correct answer used by the mock LLM (never sent to a live model)."""

    headline: str
    root_cause: str
    confidence: float
    suspect_kind: str
    suspect_ref: str
    suspect_summary: str
    blast_radius: str
    user_facing: str
    actions: list[dict]
    monitor: list[str]
    runbook_id: str


@dataclass
class Scenario:
    id: str
    title: str
    severity: str
    services: list[str]
    symptom: str
    summary: str
    detected_at: str
    deploys: list[Deploy]
    logs: list[LogEntry]
    runbooks: list[Runbook]
    ground_truth: GroundTruth
    # Eval-only metadata: where the case came from, and the decoys a hypothesis must not
    # blame. Ignored by the pipeline itself.
    source: dict | None = None
    red_herrings: list[dict] = field(default_factory=list)

    @property
    def detected_dt(self) -> datetime:
        return parse_iso(self.detected_at)

    def summary_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "severity": self.severity,
            "services": self.services,
            "symptom": self.symptom,
            "detected_at": self.detected_at,
        }

    def public_dict(self) -> dict:
        """Full detail minus the answer key."""
        d = asdict(self)
        d.pop("ground_truth", None)
        return d


@dataclass
class Event:
    type: str
    agent: str | None
    message: str
    data: dict | None = None
    ts: str = field(default_factory=lambda: iso(utcnow()))
    id: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Run:
    id: str
    scenario_id: str
    status: str = "pending"  # pending | running | completed | failed
    started_at: str = field(default_factory=lambda: iso(utcnow()))
    events: list[Event] = field(default_factory=list)
    hypothesis: dict | None = None
    next_event_id: int = 0
    task: Any = None  # asyncio.Task, kept alive

    def add_event(
        self,
        type: str,
        agent: str | None,
        message: str,
        data: dict | None = None,
    ) -> Event:
        ev = Event(type=type, agent=agent, message=message, data=data, id=self.next_event_id)
        self.next_event_id += 1
        self.events.append(ev)
        return ev

    @staticmethod
    def new(scenario_id: str) -> "Run":
        return Run(id=uuid.uuid4().hex[:12], scenario_id=scenario_id)

    def snapshot(self) -> dict:
        return {
            "run_id": self.id,
            "scenario_id": self.scenario_id,
            "status": self.status,
            "started_at": self.started_at,
            "events": [e.to_dict() for e in self.events],
            "hypothesis": self.hypothesis,
        }
