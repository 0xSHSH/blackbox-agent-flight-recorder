export type RunResponse = {
  run_id: string;
  status: "running" | "success" | "failure";
  trace_id: string | null;
  duration_ms: number;
  loop_iterations: number;
  summary: string | null;
  error_type: string | null;
  incident_id: string | null;
};

export type Evidence = {
  evidence_id: string;
  signal: string;
  source: string;
  finding: string;
  observed_value: number | null;
  threshold: number | null;
  reference: Record<string, unknown>;
};

export type Incident = {
  id: string;
  run_id: string;
  alert_name: string;
  fault_type: string;
  status: string;
  root_cause: string | null;
  confidence: number | null;
  evidence: Evidence[];
  proposal: {
    id: string;
    action_key: string;
    description: string;
    dry_run_output: Record<string, unknown>;
    status: string;
  } | null;
};

async function jf<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json() as Promise<T>;
}

export const api = {
  startRun: (goal: string, fault_mode: string | null) =>
    jf<RunResponse>("/api/runs", {
      method: "POST",
      body: JSON.stringify({ goal, fault_mode }),
    }),
  getIncident: (id: string) => jf<Incident>(`/api/incidents/${id}`),
  investigate: (id: string) =>
    jf<{ proposal_id: string }>(`/api/incidents/${id}/investigate`, {
      method: "POST",
    }),
  approve: (proposalId: string) =>
    jf<{ replay_id: string; success: boolean; new_run_id: string; before_ms: number; after_ms: number }>(
      `/api/remediations/${proposalId}/approve`,
      { method: "POST", body: JSON.stringify({ actor: "demo-user" }) }
    ),
  reject: (proposalId: string) =>
    jf(`/api/remediations/${proposalId}/reject`, {
      method: "POST",
      body: JSON.stringify({ actor: "demo-user" }),
    }),
  comparison: (incidentId: string) =>
    jf<any>(`/api/incidents/${incidentId}/comparison`),
  reset: () => jf<{ reset: boolean }>("/api/demo/reset", { method: "POST" }),
};
