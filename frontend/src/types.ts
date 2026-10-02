// Types mirroring the SRE Nexus backend payloads.

export type EventType =
  | "run_started"
  | "agent_started"
  | "tool_call"
  | "tool_result"
  | "finding"
  | "agent_completed"
  | "hypothesis"
  | "run_completed"
  | "error";

export const EVENT_TYPES: EventType[] = [
  "run_started",
  "agent_started",
  "tool_call",
  "tool_result",
  "finding",
  "agent_completed",
  "hypothesis",
  "run_completed",
  "error",
];

export interface AgentEvent {
  id: number;
  type: EventType;
  agent: string | null;
  message: string;
  data: Record<string, unknown> | null;
  ts: string;
}

export interface ScenarioSummary {
  id: string;
  title: string;
  severity: string;
  services: string[];
  symptom: string;
  detected_at: string;
}

export interface Deploy {
  id: string;
  service: string;
  version: string;
  author: string;
  deployed_at: string;
  change_summary: string;
  files: string[];
  risk: string;
  commit: string;
}

export interface Runbook {
  id: string;
  title: string;
  tags: string[];
  steps: string[];
  owner: string;
  path: string;
}

export interface ScenarioDetail extends ScenarioSummary {
  summary: string;
  deploys: Deploy[];
  logs: unknown[];
  runbooks: Runbook[];
}

export interface ErrorSignature {
  signature: string;
  count: number;
  first_seen: string;
  last_seen: string;
  sample: string;
  trace_id: string;
  services: string[];
  levels: string[];
  share: number;
  minutes_after_suspect: number | null;
}

export type FindingKey = "deploy" | "logs" | "runbooks";

export interface Finding {
  key: FindingKey;
  title: string;
  payload: Record<string, any>;
}

export interface RecommendedAction {
  priority: number;
  action: string;
  command: string | null;
}

export interface Hypothesis {
  title: string;
  root_cause: string;
  confidence: number;
  primary_suspect: { kind: string; ref: string; summary: string };
  evidence: string[];
  impact: { blast_radius: string; user_facing: string };
  recommended_actions: RecommendedAction[];
  monitor: string[];
  runbook_id: string | null;
  runbook: Runbook | null;
  reasoning_mode?: string;
}

export interface Health {
  status: string;
  llm_mode: "live" | "mock";
  model: string;
  agents: string[];
  scenarios: number;
}

export type RunStatus = "idle" | "running" | "completed" | "failed";
