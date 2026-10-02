import Link from "next/link";

const AGENTS = [
  {
    name: "deploy_agent",
    role: "Deployment correlation",
    does: "Scans the 3h deploy window across all services, isolates the suspect that landed before detection, and flags unrelated deploys so they are not blamed.",
    out: "prime suspect + Δ minutes before detection",
  },
  {
    name: "log_agent",
    role: "Error clustering",
    does: "Groups the error stream into patterns, ranks by volume and share, pulls raw sample lines, and measures whether onset follows the suspect deploy.",
    out: "ranked signatures + temporal correlation",
  },
  {
    name: "runbook_agent",
    role: "Playbook retrieval",
    does: "Scores every runbook against the symptom, the dominant error signature and the suspect change summary, returning the best fit with matched signals.",
    out: "best-fit runbook + relevance score",
  },
  {
    name: "synthesis_agent",
    role: "Root-cause reasoning",
    does: "Merges all findings into one hypothesis: root cause, confidence, evidence trail, blast radius, ordered remediation commands and the runbook to follow.",
    out: "cited hypothesis, confidence, actions",
  },
];

const DIAGRAM = `  pager fires
      │
      ▼
┌───────────────┐   findings    ┌──────────────┐
│  orchestrator │──────────────▶│  4 agents    │
│  (event log)  │◀──────────────│  deploy      │
└───────┬───────┘   SSE stream  │  log         │
        │                       │  runbook     │
        │                       │  synthesis   │
        ▼                       └──────┬───────┘
┌───────────────┐   tools            │
│   dashboard   │◀──────────────────┘
└───────────────┘`;

export default function CaseStudy() {
  return (
    <>
      <nav className="nav">
        <Link className="wordmark" href="/">
          shivayogi<span>.</span>
        </Link>
        <div className="nav-links">
          <Link className="btn ghost" href="/" style={{ padding: "9px 20px" }}>
            ← All work
          </Link>
        </div>
      </nav>

      <header className="case-hero">
        <Link className="back-link" href="/">
          ← Back to portfolio
        </Link>
        <div className="eyebrow" style={{ justifyContent: "flex-start" }}>
          Case study
        </div>
        <h1>SRE Nexus — agentic incident triage for on-call engineers</h1>
        <p className="lede">
          When production breaks, responders lose 40–60% of their first triage window hunting for
          the deploy, the error logs and the runbook across three different tools. SRE Nexus runs a
          small team of AI agents that gather that context and return a{" "}
          <strong style={{ color: "var(--ink)" }}>cited root-cause hypothesis</strong> — with the
          evidence trail, blast radius and exact commands to remediate.
        </p>
        <div className="links">
          <a className="link-pill primary" href="https://sre-nexus.onrender.com" target="_blank" rel="noreferrer">
            Live demo
          </a>
          <a className="link-pill" href="https://github.com/muttu2244/SRE_Nexus" target="_blank" rel="noreferrer">
            Source code
          </a>
        </div>
      </header>

      <section className="section" style={{ paddingTop: 24 }}>
        <div className="diagram">{DIAGRAM}</div>
      </section>

      <section className="section" style={{ paddingTop: 24 }}>
        <div className="case-grid">
          <div className="metric">
            <div className="num">~6s</div>
            <div className="label">from alert to root-cause hypothesis (vs. 20–40 min of manual hunting)</div>
          </div>
          <div className="metric">
            <div className="num">4</div>
            <div className="label">specialised agents, each with its own tools and findings</div>
          </div>
          <div className="metric">
            <div className="num">0</div>
            <div className="label">API keys required — deterministic reasoning makes it free and abuse-proof</div>
          </div>
        </div>
      </section>

      <section className="section" style={{ paddingTop: 8 }}>
        <div className="prose">
          <h3>The problem</h3>
          <p>
            Triage is a retrieval problem wearing a costume. The information needed to name a root
            cause already exists — in deployment history, in the log stream, in the runbook wiki —
            but it is fragmented across tools that do not talk to each other. The engineer doing the
            triage becomes the integration layer.
          </p>
          <p>
            The design goal was therefore narrow and strict: <strong style={{ color: "var(--ink)" }}>agents
            retrieve, one agent reasons</strong>. Retrieval stays deterministic and testable (a
            deployment query either returns a deploy or it does not), and only the final
            interpretation is handed to a language model, with evidence it must cite.
          </p>

          <h3>How it works</h3>
          <ul>
            <li>
              <strong style={{ color: "var(--ink)" }}>Deterministic tools.</strong> Agents call
              plain functions for deploys, logs and runbooks — the same seam where real GitHub,
              Datadog or wiki integrations would drop in.
            </li>
            <li>
              <strong style={{ color: "var(--ink)" }}>Cross-agent evidence.</strong> The log agent
              measures when the dominant error first appeared relative to the suspect deploy; that
              correlation is the load-bearing signal in the final hypothesis.
            </li>
            <li>
              <strong style={{ color: "var(--ink)" }}>Streamed reasoning.</strong> Every tool call,
              finding and conclusion is pushed over SSE, so the dashboard shows the investigation
              as it happens instead of a single verdict dropped at the end.
            </li>
            <li>
              <strong style={{ color: "var(--ink)" }}>Model-optional.</strong> With no API key the
              synthesis step runs deterministic mock reasoning that produces the same shape — so the
              demo is free to run publicly and cannot be abused to drain anyone's credits.
            </li>
          </ul>

          <h3>The agent team</h3>
          <table className="spec">
            <thead>
              <tr>
                <th>Agent</th>
                <th>What it does</th>
                <th>Produces</th>
              </tr>
            </thead>
            <tbody>
              {AGENTS.map((a) => (
                <tr key={a.name}>
                  <td>
                    <code className="inline">{a.name}</code>
                    <div style={{ color: "var(--muted)", fontSize: 13, marginTop: 4 }}>{a.role}</div>
                  </td>
                  <td>{a.does}</td>
                  <td>{a.out}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <h3>Engineering decisions worth calling out</h3>
          <ul>
            <li>
              <strong style={{ color: "var(--ink)" }}>Evidence is derived, not written.</strong> Test
              suites assert that the agents surface the correct deploy, error pattern and runbook for
              every scenario — the tests would fail if an agent stopped reasoning and started
              guessing.
            </li>
            <li>
              <strong style={{ color: "var(--ink)" }}>One container, one port.</strong> A
              multi-stage Docker image builds the React dashboard with Node and serves it from the
              FastAPI process, which keeps SSE simple and makes the deploy a single unit.
            </li>
            <li>
              <strong style={{ color: "var(--ink)" }}>Graceful degradation.</strong> A live-model
              timeout or malformed response falls back to deterministic reasoning rather than
              failing a page mid-incident.
            </li>
          </ul>

          <h3>Stack</h3>
          <div className="tag-row">
            {["Python", "FastAPI", "asyncio + SSE", "React 18", "TypeScript", "Vite", "Docker",
              "pytest", "OpenAI-compatible LLMs"].map((t) => (
              <span className="tag" key={t}>
                {t}
              </span>
            ))}
          </div>

          <p style={{ marginTop: 34 }}>
            <Link className="link-pill primary" href="https://sre-nexus.onrender.com" target="_blank" rel="noreferrer">
              Try the live demo →
            </Link>
          </p>
        </div>
      </section>

      <footer className="footer">© {new Date().getFullYear()} Shivayogi Math</footer>
    </>
  );
}