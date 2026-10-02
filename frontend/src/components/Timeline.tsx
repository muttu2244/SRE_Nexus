import { useEffect, useRef, useState } from "react";
import type { AgentEvent, EventType, RunStatus } from "../types";

const ICON: Record<EventType, string> = {
  run_started: "▶",
  agent_started: "◆",
  tool_call: "❯",
  tool_result: "·",
  finding: "◎",
  agent_completed: "✓",
  hypothesis: "★",
  run_completed: "■",
  error: "✗",
};

const AGENT_LABEL: Record<string, string> = {
  orchestrator: "orchestrator",
  deploy_agent: "deploy agent",
  log_agent: "log agent",
  runbook_agent: "runbook agent",
  synthesis_agent: "synthesis agent",
};

function clock(iso: string): string {
  return new Date(iso).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

interface Props {
  events: AgentEvent[];
  status: RunStatus;
  elapsed: number;
}

export default function Timeline({ events, status, elapsed }: Props) {
  const endRef = useRef<HTMLDivElement>(null);
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [events.length]);

  const toggle = (id: number) =>
    setExpanded((prev) => ({ ...prev, [id]: !prev[id] }));

  return (
    <section className="timeline-panel">
      <div className="panel-head">
        <div className="panel-label">AGENT TIMELINE</div>
        <div className="panel-head-right">
          {status !== "idle" && (
            <span className={`status-pill ${status}`}>
              {status === "running" ? "RUNNING" : status.toUpperCase()}
            </span>
          )}
          <span className="clock">
            {status === "running"
              ? `${elapsed.toFixed(1)}s`
              : status === "completed"
                ? `t+${elapsed.toFixed(1)}s to root cause`
                : ""}
          </span>
        </div>
      </div>

      <div className="timeline">
        {events.length === 0 && (
          <div className="timeline-empty">
            <div className="empty-mark">⬢</div>
            <p>
              Select an incident and hit <strong>run triage</strong>.
              <br />
              Four agents will hunt deploys, logs, and runbooks in parallel-ish order,
              then synthesize a root-cause hypothesis.
            </p>
          </div>
        )}

        {events.map((ev) => {
          const isTool = ev.type === "tool_call" || ev.type === "tool_result";
          const canExpand =
            ev.type === "tool_result" && ev.data && "result" in ev.data;
          const showJson = canExpand && expanded[ev.id];
          return (
            <div key={ev.id}>
              <div className={`ev ev-${ev.type} agent-${ev.agent ?? "system"}`}>
                <span className="ev-icon">{ICON[ev.type]}</span>
                <span className="ev-agent">
                  {AGENT_LABEL[ev.agent ?? ""] ?? ev.agent ?? ""}
                </span>
                <span className={`ev-msg ${isTool ? "mono" : ""}`}>{ev.message}</span>
                {canExpand && (
                  <button className="ev-toggle" onClick={() => toggle(ev.id)}>
                    {showJson ? "hide" : "json"}
                  </button>
                )}
                <span className="ev-time">{clock(ev.ts)}</span>
              </div>
              {showJson && (
                <pre className="ev-json">
                  {JSON.stringify((ev.data as any)?.result, null, 2)}
                </pre>
              )}
            </div>
          );
        })}
        <div ref={endRef} />
      </div>
    </section>
  );
}
