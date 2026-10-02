import type { RunStatus, ScenarioDetail, ScenarioSummary } from "../types";

const SEVERITY_CLASS: Record<string, string> = {
  "SEV-1": "sev1",
  "SEV-2": "sev2",
  "SEV-3": "sev3",
};

function timeAgo(iso: string): string {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.round(mins / 60);
  return hrs < 24 ? `${hrs}h ago` : `${Math.round(hrs / 24)}d ago`;
}

interface Props {
  scenarios: ScenarioSummary[];
  selectedId: string | null;
  detail: ScenarioDetail | null;
  status: RunStatus;
  onSelect: (id: string) => void;
  onRun: () => void;
}

export default function Sidebar({ scenarios, selectedId, detail, status, onSelect, onRun }: Props) {
  const running = status === "running";
  return (
    <aside className="sidebar">
      <div className="panel-label">ACTIVE INCIDENTS</div>
      <ul className="scenario-list">
        {scenarios.map((s) => (
          <li
            key={s.id}
            className={`scenario-item ${s.id === selectedId ? "selected" : ""}`}
            onClick={() => onSelect(s.id)}
          >
            <div className="scenario-head">
              <span className={`sev ${SEVERITY_CLASS[s.severity] ?? ""}`}>{s.severity}</span>
              <span className="scenario-title">{s.title}</span>
            </div>
            <div className="scenario-sub">
              <span className="svc-chip">{s.services.join(", ")}</span>
              <span className="muted">{timeAgo(s.detected_at)}</span>
            </div>
          </li>
        ))}
      </ul>

      {detail && (
        <div className="incident-card">
          <div className="panel-label">INCIDENT BRIEF</div>
          <p className="brief-summary">{detail.summary}</p>
          <div className="kv">
            <span className="k">symptom</span>
            <span className="v mono">{detail.symptom}</span>
          </div>
          <div className="kv">
            <span className="k">services</span>
            <span className="v">
              {detail.services.map((svc) => (
                <span key={svc} className="svc-chip">
                  {svc}
                </span>
              ))}
            </span>
          </div>
          <div className="kv">
            <span className="k">detected</span>
            <span className="v">{timeAgo(detail.detected_at)}</span>
          </div>
        </div>
      )}

      <button className="run-btn" onClick={onRun} disabled={running || !detail}>
        {running ? (
          <>
            <span className="spinner" /> triaging…
          </>
        ) : status === "completed" || status === "failed" ? (
          "↻ re-run triage"
        ) : (
          "▶ run triage"
        )}
      </button>

      <div className="sidebar-foot">
        agents: deploy · log · runbook · synthesis
        <br />
        data source: simulated incident backend
      </div>
    </aside>
  );
}
