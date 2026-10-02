import { useState } from "react";
import type { Hypothesis } from "../types";

function ConfidenceBar({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  return (
    <div className="conf">
      <div className="conf-track">
        <div className="conf-fill" style={{ width: `${pct}%` }} />
      </div>
      <span className="conf-num">{pct}%</span>
    </div>
  );
}

export default function HypothesisCard({ h, elapsed }: { h: Hypothesis; elapsed: number }) {
  const [copied, setCopied] = useState<string | null>(null);

  const copy = async (cmd: string) => {
    try {
      await navigator.clipboard.writeText(cmd);
      setCopied(cmd);
      setTimeout(() => setCopied(null), 1500);
    } catch {
      /* clipboard may be unavailable */
    }
  };

  return (
    <section className="hypothesis">
      <div className="panel-head">
        <div className="panel-label accent">ROOT CAUSE HYPOTHESIS</div>
        <span className="conf-badge">
          confidence <ConfidenceBar value={h.confidence} />
        </span>
      </div>

      <h2 className="hyp-title">{h.title}</h2>
      <p className="hyp-root">{h.root_cause}</p>

      {h.primary_suspect && (
        <div className="suspect-line">
          <span className="suspect-kind">{h.primary_suspect.kind}</span>
          <span className="mono strong">{h.primary_suspect.ref}</span>
          <span className="muted small">{h.primary_suspect.summary}</span>
        </div>
      )}

      <div className="panel-label">EVIDENCE</div>
      <ul className="evidence">
        {h.evidence.map((e, i) => (
          <li key={i}>{e}</li>
        ))}
      </ul>

      <div className="impact-grid">
        <div>
          <div className="panel-label">BLAST RADIUS</div>
          <p>{h.impact.blast_radius}</p>
        </div>
        <div>
          <div className="panel-label">USER-FACING</div>
          <p>{h.impact.user_facing}</p>
        </div>
      </div>

      <div className="panel-label">RECOMMENDED ACTIONS</div>
      <ol className="actions">
        {h.recommended_actions.map((a) => (
          <li key={a.priority}>
            <div className="action-text">{a.action}</div>
            {a.command && (
              <code className="cmd mono" onClick={() => copy(a.command!)}>
                <span className="prompt">$</span> {a.command}
                <span className="copy">{copied === a.command ? "copied ✓" : "copy"}</span>
              </code>
            )}
          </li>
        ))}
      </ol>

      <div className="panel-label">WATCH AFTER FIX</div>
      <div className="monitor-chips">
        {h.monitor.map((m) => (
          <span key={m} className="tag accent-tag">
            {m}
          </span>
        ))}
      </div>

      {h.runbook && (
        <details className="runbook-box">
          <summary>
            📖 runbook · {h.runbook.title} <span className="muted">({h.runbook.owner})</span>
          </summary>
          <ol className="rb-steps">
            {h.runbook.steps.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ol>
        </details>
      )}

      <div className="hyp-foot muted small">
        time to hypothesis: {elapsed.toFixed(1)}s · reasoning mode:{" "}
        {h.reasoning_mode ?? "mock"}
      </div>
    </section>
  );
}
