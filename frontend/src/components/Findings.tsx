import type { Finding, RunStatus } from "../types";

function timeAgo(iso: string): string {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.round(mins / 60);
  return hrs < 24 ? `${hrs}h ago` : `${Math.round(hrs / 24)}d ago`;
}

function Section({
  title,
  ready,
  children,
}: {
  title: string;
  ready: boolean;
  children: React.ReactNode;
}) {
  return (
    <section className="find-card">
      <div className="panel-head">
        <div className="panel-label">{title}</div>
        <span className={`find-state ${ready ? "ready" : ""}`}>
          {ready ? "ready" : "pending…"}
        </span>
      </div>
      {ready ? children : <div className="pending-bar" />}
    </section>
  );
}

interface Props {
  findings: Partial<Record<string, Finding>>;
  status: RunStatus;
}

export default function Findings({ findings }: Props) {
  const deploy = findings.deploy;
  const logs = findings.logs;
  const runbooks = findings.runbooks;

  return (
    <>
      <Section title="FINDING · DEPLOYMENTS" ready={!!deploy}>
        {deploy && (
          <DeployBody payload={deploy.payload} />
        )}
      </Section>

      <Section title="FINDING · ERROR LOGS" ready={!!logs}>
        {logs && <LogsBody payload={logs.payload} />}
      </Section>

      <Section title="FINDING · RUNBOOKS" ready={!!runbooks}>
        {runbooks && <RunbookBody payload={runbooks.payload} />}
      </Section>
    </>
  );
}

function DeployBody({ payload }: { payload: any }) {
  const suspect = payload.suspect;
  const others = (payload.deploys ?? []).filter(
    (d: any) => suspect && d.id !== suspect.id,
  );
  return (
    <div className="find-body">
      {suspect ? (
        <div className="suspect">
          <div className="suspect-head">
            <span className="mono strong">
              {suspect.service} {suspect.version}
            </span>
            <span className={`risk risk-${suspect.risk}`}>{suspect.risk} risk</span>
          </div>
          <div className="muted small">
            {suspect.author} · commit {suspect.commit} · landed{" "}
            <strong>{payload.minutes_before_detection}m before detection</strong> ·{" "}
            {timeAgo(suspect.deployed_at)}
          </div>
          <div className="change">{suspect.change_summary}</div>
          <div className="files mono">
            {(suspect.files ?? []).map((f: string) => (
              <span key={f} className="file-chip">
                {f}
              </span>
            ))}
          </div>
        </div>
      ) : (
        <div className="muted">No deploy to affected services in the window.</div>
      )}

      {others.length > 0 && (
        <div className="deploy-others">
          <div className="sub-label">other deploys in window</div>
          {others.map((d: any) => (
            <div key={d.id} className="deploy-row">
              <span className="mono">{d.version}</span>
              <span className="muted">{d.service}</span>
              <span className="muted small">{timeAgo(d.deployed_at)}</span>
              <span className={`risk risk-${d.risk}`}>{d.risk}</span>
            </div>
          ))}
        </div>
      )}
      {(payload.other_services_seen ?? []).length > 0 && (
        <div className="muted small">
          also shipped (other services): {payload.other_services_seen.join(", ")}
        </div>
      )}
    </div>
  );
}

function LogsBody({ payload }: { payload: any }) {
  const interp = payload.interpretation ?? {};
  return (
    <div className="find-body">
      {interp.summary && <p className="log-summary">{interp.summary}</p>}
      <table className="sig-table">
        <thead>
          <tr>
            <th>pattern</th>
            <th>count</th>
            <th>share</th>
            <th>first seen</th>
            <th>vs deploy</th>
          </tr>
        </thead>
        <tbody>
          {(payload.signatures ?? []).map((s: any) => (
            <tr key={s.signature}>
              <td className="mono sig">{s.signature}</td>
              <td className="num">{s.count}</td>
              <td className="num">{s.share}%</td>
              <td className="muted small">{timeAgo(s.first_seen)}</td>
              <td className="num">
                {s.minutes_after_suspect === null ? (
                  <span className="muted">—</span>
                ) : s.minutes_after_suspect >= 0 ? (
                  <span className="after">+{s.minutes_after_suspect}m</span>
                ) : (
                  <span className="before">{s.minutes_after_suspect}m</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {Object.entries(payload.samples ?? {}).map(([sig, lines]) => (
        <details key={sig} className="samples">
          <summary>sample lines · {sig}</summary>
          {(lines as any[]).map((l, i) => (
            <div key={i} className="log-line mono">
              <span className="log-ts">{new Date(l.ts).toLocaleTimeString([], { hour12: false })}</span>
              <span className={`lvl lvl-${l.level.toLowerCase()}`}>{l.level}</span>
              <span>{l.message}</span>
            </div>
          ))}
        </details>
      ))}

      {(interp.contributing_factors ?? []).length > 0 && (
        <details className="samples">
          <summary>contributing factors</summary>
          <ul className="factors">
            {interp.contributing_factors.map((f: string, i: number) => (
              <li key={i}>{f}</li>
            ))}
          </ul>
        </details>
      )}
      <div className="muted small">mode: {payload.reasoning_mode ?? "—"}</div>
    </div>
  );
}

function RunbookBody({ payload }: { payload: any }) {
  const matches = payload.matches ?? [];
  if (!matches.length) return <div className="muted">No runbook matched.</div>;
  return (
    <div className="find-body">
      <div className="muted small query mono">query: {payload.query}</div>
      {matches.map((m: any, i: number) => (
        <div key={m.id} className={`rb-row ${i === 0 ? "best" : ""}`}>
          <div className="rb-head">
            <span className="rb-title">
              {i === 0 ? "★ " : ""}
              {m.title}
            </span>
            <span className="rb-score">score {m.score}</span>
          </div>
          <div className="rb-tags">
            {m.tags.map((t: string) => (
              <span key={t} className="tag">
                {t}
              </span>
            ))}
            <span className="muted small">{m.path}</span>
          </div>
        </div>
      ))}
      <details className="samples">
        <summary>steps · {matches[0].title}</summary>
        <ol className="rb-steps">
          {matches[0].steps.map((s: string, i: number) => (
            <li key={i}>{s}</li>
          ))}
        </ol>
      </details>
    </div>
  );
}
