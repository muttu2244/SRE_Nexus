import type { Health, ScenarioDetail, ScenarioSummary } from "./types";

async function json<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    const body = await resp.text().catch(() => "");
    throw new Error(`${resp.status} ${resp.statusText}: ${body}`);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  health: (): Promise<Health> => fetch("/api/health").then((r) => json<Health>(r)),
  scenarios: (): Promise<ScenarioSummary[]> =>
    fetch("/api/scenarios").then((r) => json<ScenarioSummary[]>(r)),
  scenario: (id: string): Promise<ScenarioDetail> =>
    fetch(`/api/scenarios/${id}`).then((r) => json<ScenarioDetail>(r)),
  startTriage: (scenarioId: string): Promise<{ run_id: string }> =>
    fetch("/api/triage", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scenario_id: scenarioId }),
    }).then((r) => json<{ run_id: string }>(r)),
};

export function streamUrl(runId: string): string {
  return `/api/triage/${runId}/stream`;
}
