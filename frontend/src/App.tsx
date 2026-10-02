import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, streamUrl } from "./api";
import Findings from "./components/Findings";
import HypothesisCard from "./components/HypothesisCard";
import Sidebar from "./components/Sidebar";
import Timeline from "./components/Timeline";
import type {
  AgentEvent,
  Finding,
  Health,
  Hypothesis,
  RunStatus,
  ScenarioDetail,
  ScenarioSummary,
} from "./types";
import { EVENT_TYPES } from "./types";

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ScenarioDetail | null>(null);
  const [status, setStatus] = useState<RunStatus>("idle");
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [hypothesis, setHypothesis] = useState<Hypothesis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [elapsed, setElapsed] = useState(0);

  const esRef = useRef<EventSource | null>(null);
  const startedAtRef = useRef(0);
  const finishedRef = useRef(false);

  // -- boot ----------------------------------------------------------------
  useEffect(() => {
    api.health().then(setHealth).catch((e) => setError(String(e)));
    api
      .scenarios()
      .then((list) => {
        setScenarios(list);
        setSelectedId((cur) => cur ?? list[0]?.id ?? null);
      })
      .catch((e) => setError(String(e)));
    return () => esRef.current?.close();
  }, []);

  // -- scenario detail -----------------------------------------------------
  useEffect(() => {
    if (!selectedId) return;
    setDetail(null);
    api.scenario(selectedId).then(setDetail).catch((e) => setError(String(e)));
  }, [selectedId]);

  // -- elapsed ticker while running ---------------------------------------
  useEffect(() => {
    if (status !== "running") return;
    const timer = setInterval(
      () => setElapsed((performance.now() - startedAtRef.current) / 1000),
      100,
    );
    return () => clearInterval(timer);
  }, [status]);

  const closeStream = useCallback(() => {
    esRef.current?.close();
    esRef.current = null;
  }, []);

  // -- run triage ----------------------------------------------------------
  const runTriage = useCallback(async () => {
    if (!selectedId || status === "running") return;
    closeStream();
    setEvents([]);
    setHypothesis(null);
    setError(null);
    setStatus("running");
    setElapsed(0);
    finishedRef.current = false;
    startedAtRef.current = performance.now();
    try {
      const { run_id } = await api.startTriage(selectedId);
      const es = new EventSource(streamUrl(run_id));
      esRef.current = es;

      const handle = (evt: Event) => {
        const data = JSON.parse((evt as MessageEvent).data) as AgentEvent;
        setEvents((prev) => [...prev, data]);
        if (data.type === "hypothesis") {
          setHypothesis(data.data as unknown as Hypothesis);
        } else if (data.type === "run_completed") {
          setElapsed((performance.now() - startedAtRef.current) / 1000);
          finishedRef.current = true;
          setStatus("completed");
          closeStream();
        } else if (data.type === "error") {
          finishedRef.current = true;
          setStatus("failed");
          setError(data.message);
          closeStream();
        }
      };
      EVENT_TYPES.forEach((t) => es.addEventListener(t, handle));
      es.onerror = () => {
        // The server ends the stream when the run finishes — that is not an error.
        if (esRef.current === es && !finishedRef.current) {
          setStatus("failed");
          setError("event stream disconnected");
          closeStream();
        }
      };
    } catch (e) {
      setStatus("failed");
      setError(String(e));
    }
  }, [selectedId, status, closeStream]);

  // -- derive findings from the event stream -------------------------------
  const findings = useMemo(() => {
    const byKey: Partial<Record<string, Finding>> = {};
    for (const ev of events) {
      if (ev.type === "finding" && ev.data) {
        const f = ev.data as unknown as Finding;
        byKey[f.key] = f;
      }
    }
    return byKey;
  }, [events]);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">⬢</span>
          <span className="brand-name">SRE NEXUS</span>
          <span className="brand-tag">agentic incident triage</span>
        </div>
        <div className="topbar-right">
          <span className={`mode-badge ${health?.llm_mode ?? ""}`}>
            {health
              ? health.llm_mode === "live"
                ? `LLM · ${health.model}`
                : "LLM · deterministic mock"
              : "…"}
          </span>
          <span className={`conn-dot ${health ? "ok" : "bad"}`} title="backend health" />
        </div>
      </header>

      {error && (
        <div className="error-bar" onClick={() => setError(null)}>
          {error} <span className="dismiss">✕</span>
        </div>
      )}

      <div className="workspace">
        <Sidebar
          scenarios={scenarios}
          selectedId={selectedId}
          detail={detail}
          status={status}
          onSelect={setSelectedId}
          onRun={runTriage}
        />
        <main className="center">
          <Timeline events={events} status={status} elapsed={elapsed} />
        </main>
        <aside className="right">
          {hypothesis && <HypothesisCard h={hypothesis} elapsed={elapsed} />}
          <Findings findings={findings} status={status} />
        </aside>
      </div>
    </div>
  );
}
