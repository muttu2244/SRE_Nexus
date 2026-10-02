import Link from "next/link";
import { profile, projects, skillGroups, featuredProject } from "@/lib/projects";

const MOCK_ROWS = [
  { icon: "◆", who: "deploy agent", what: "search_deploys({ services: payments-api })", t: "12:45:21", color: "#f0b429" },
  { icon: "◎", who: "deploy agent", what: "Prime suspect: v2.31.0 landed 2m before detection", t: "12:45:21", color: "#f0b429" },
  { icon: "◆", who: "log agent", what: "aggregate_errors() → 1,697 events · 3 patterns", t: "12:45:22", color: "#4cc2ff" },
  { icon: "◎", who: "log agent", what: "Dominant: payments.invalid_header — 47.8%", t: "12:45:23", color: "#4cc2ff" },
  { icon: "◆", who: "runbook agent", what: "best-fit: Rollback payments-api (score 30)", t: "12:45:24", color: "#a78bfa" },
  { icon: "★", who: "synthesis agent", what: "hypothesis ready · confidence 92%", t: "12:45:26", color: "#34d399" },
];

const HERO_CHIPS = [
  "LLM agents",
  "Python",
  "Java",
  "TypeScript",
  "AWS",
  "Docker",
  "Observability",
  "Incident response",
];

export default function Home() {
  const featured = featuredProject();

  return (
    <>
      <nav className="nav">
        <a className="wordmark" href="#top">
          shivayogi<span>.</span>
        </a>
        <div className="nav-links">
          <a href="#about" className="hide-sm">
            About
          </a>
          <a href="#skills" className="hide-sm">
            Skills
          </a>
          <a href="#work" className="hide-sm">
            Work
          </a>
          <a className="btn ghost" href="#contact" style={{ padding: "9px 20px" }}>
            Contact
          </a>
        </div>
      </nav>

      <header className="hero" id="top">
        <div className="eyebrow">{profile.role}</div>
        <h1>
          I build AI systems that hold up <em>in production</em>.
        </h1>
        <p className="lede">{profile.tagline}</p>
        <div className="btn-row">
          <a className="btn primary" href="#work">
            See my work
          </a>
          <a className="btn ghost" href={`mailto:${profile.email}`}>
            Email me
          </a>
        </div>
        <div className="chips">
          {HERO_CHIPS.map((s) => (
            <span className="chip" key={s}>
              {s}
            </span>
          ))}
        </div>
      </header>

      <section className="section" id="about">
        <div className="about">
          <div>
            <h2 style={{ fontSize: 30, marginBottom: 20 }}>About</h2>
            <p>{profile.about}</p>
            <p>
              Most recently I built <strong style={{ color: "var(--ink)" }}>SRE Nexus</strong>, an
              agentic triage system that gives on-call engineers a cited root-cause hypothesis in
              seconds instead of a scavenger hunt across deploy logs, error streams and runbooks.
            </p>
          </div>
          <div className="fact-card">
            <div className="fact">
              <span className="k">Role</span>
              <span className="v">{profile.role}</span>
            </div>
            <div className="fact">
              <span className="k">Focus</span>
              <span className="v">AI/ML Ops &amp; automation</span>
            </div>
            <div className="fact">
              <span className="k">Stack</span>
              <span className="v">Python, Java, AWS</span>
            </div>
            <div className="fact">
              <span className="k">Based in</span>
              <span className="v">{profile.location}</span>
            </div>
          </div>
        </div>
      </section>

      <section className="section" id="skills" style={{ paddingTop: 10 }}>
        <div className="section-head">
          <h2>What I work with</h2>
          <p>Tools picked for shipping reliable automation, not for collecting badges.</p>
          <div className="rule" />
        </div>
        <div className="skill-grid">
          {skillGroups.map((g) => (
            <div className="skill-card" key={g.title}>
              <h3>{g.title}</h3>
              <ul>
                {g.items.map((i) => (
                  <li key={i}>{i}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <section className="section" id="work">
        <div className="section-head">
          <h2>Selected work</h2>
          <p>Things I designed, shipped and can walk you through end to end.</p>
          <div className="rule" />
        </div>

        <div className="project-grid">
          <article className="project-card featured">
            <div>
              <div className="card-icon">⬢</div>
              <h3 style={{ marginTop: 14 }}>{featured.title}</h3>
              <p>{featured.blurb}</p>
              <div className="tag-row">
                {featured.tags.map((t) => (
                  <span className="tag" key={t}>
                    {t}
                  </span>
                ))}
              </div>
              <div className="links">
                {featured.links?.map((l, i) => (
                  <a
                    key={l.label}
                    className={`link-pill ${i === 0 ? "primary" : ""}`}
                    href={l.href}
                    target={l.href.startsWith("http") ? "_blank" : undefined}
                    rel={l.href.startsWith("http") ? "noreferrer" : undefined}
                  >
                    {l.label}
                  </a>
                ))}
              </div>
            </div>

            <div className="mock" aria-hidden="true">
              <div className="mock-head">
                <span>AGENT TIMELINE</span>
                <span>COMPLETED · 6.2s</span>
              </div>
              {MOCK_ROWS.map((r) => (
                <div className="mock-row" key={r.what}>
                  <span style={{ color: r.color }}>{r.icon}</span>
                  <span className="who" style={{ color: r.color }}>
                    {r.who}
                  </span>
                  <span className="what">{r.what}</span>
                  <span className="t">{r.t}</span>
                </div>
              ))}
              <div className="mock-hyp">
                <b>ROOT CAUSE HYPOTHESIS · 92%</b>
                payments-api v2.31.0 header validation rejects legacy idempotency keys → every
                affected charge returns 502.
              </div>
            </div>
          </article>

          {projects
            .filter((p) => !p.featured)
            .map((p) => (
              <article className="project-card" key={p.slug}>
                {p.org && <span className="org">{p.org}</span>}
                <h3>{p.title}</h3>
                <p>{p.blurb}</p>
                <div className="tag-row">
                  {p.tags.map((t) => (
                    <span className="tag" key={t}>
                      {t}
                    </span>
                  ))}
                </div>
              </article>
            ))}
        </div>
      </section>

      <section className="section" id="contact" style={{ paddingTop: 0 }}>
        <div className="contact">
          <h2>Let&rsquo;s build something reliable.</h2>
          <p>
            I&rsquo;m open to roles where AI/ML has to meet real operations — and to conversations
            about automating the boring parts of on-call.
          </p>
          <div className="contact-links">
            <a className="btn primary" href={`mailto:${profile.email}`}>
              {profile.email}
            </a>
            <a className="btn ghost" href={profile.linkedin} target="_blank" rel="noreferrer">
              LinkedIn
            </a>
            <a className="btn ghost" href={`tel:${profile.phone.replace(/\s/g, "")}`}>
              {profile.phone}
            </a>
          </div>
          <p style={{ fontSize: 14, color: "var(--muted)", margin: 0 }}>
            <Link href="/projects/sre-nexus" style={{ color: "var(--indigo)" }}>
              Read the SRE Nexus case study →
            </Link>
          </p>
        </div>
      </section>

      <footer className="footer">
        © {new Date().getFullYear()} {profile.name} · Built with Next.js
      </footer>
    </>
  );
}