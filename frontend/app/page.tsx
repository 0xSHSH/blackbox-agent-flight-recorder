"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, RunResponse } from "@/lib/api";
import { useEventStream } from "@/lib/stream";
import { EventTimeline } from "@/components/EventTimeline";
import { StatusBadge } from "@/components/StatusBadge";

type Fault = "none" | "tool_timeout" | "agent_loop";

const FAULTS: { key: Fault; label: string; desc: string }[] = [
  { key: "none", label: "Healthy run", desc: "Normal execution, no fault." },
  { key: "tool_timeout", label: "Tool timeout", desc: "Retrieval tool exceeds its latency budget." },
  { key: "agent_loop", label: "Agent loop", desc: "Planner never advances to synthesis." },
];

export default function DemoConsole() {
  const router = useRouter();
  const [goal, setGoal] = useState("What is OpenTelemetry and how does SigNoz use it?");
  const [fault, setFault] = useState<Fault>("none");
  const [running, setRunning] = useState(false);
  const [last, setLast] = useState<RunResponse | null>(null);
  const { events, clear } = useEventStream(true);

  async function run() {
    setRunning(true);
    clear();
    try {
      const res = await api.startRun(goal, fault === "none" ? null : fault);
      setLast(res);
    } finally {
      setRunning(false);
    }
  }

  async function reset() {
    await api.reset();
    clear();
    setLast(null);
  }

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <header className="mb-8 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <span className="grid h-9 w-9 place-items-center rounded-lg bg-accent text-black font-black">B</span>
            <h1 className="text-xl font-bold tracking-tight">BlackBox</h1>
            <span className="badge bg-line text-muted">AI Agent Flight Recorder</span>
          </div>
          <p className="mt-1 text-sm text-muted">
            Trace every agent decision · detect incidents · investigate with SigNoz MCP · heal &amp; replay.
          </p>
        </div>
        <button onClick={reset} className="btn-ghost">Reset demo</button>
      </header>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Control panel */}
        <section className="card p-5">
          <h2 className="text-sm font-semibold text-muted">RESEARCH GOAL</h2>
          <textarea
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
            rows={3}
            className="mt-2 w-full resize-none rounded-lg border border-line bg-panel2 p-3 text-sm outline-none focus:border-accent"
          />

          <h2 className="mt-5 text-sm font-semibold text-muted">SCENARIO</h2>
          <div className="mt-2 grid gap-2 sm:grid-cols-3">
            {FAULTS.map((f) => (
              <button
                key={f.key}
                onClick={() => setFault(f.key)}
                className={`rounded-lg border p-3 text-left transition ${
                  fault === f.key
                    ? "border-accent bg-accent/10"
                    : "border-line bg-panel2 hover:border-muted"
                }`}
              >
                <div className="text-sm font-semibold">{f.label}</div>
                <div className="mt-1 text-xs text-muted">{f.desc}</div>
              </button>
            ))}
          </div>

          <div className="mt-5 flex items-center gap-3">
            <button onClick={run} disabled={running} className="btn-primary">
              {running ? "Running…" : fault === "none" ? "Run agent" : "Inject fault & run"}
            </button>
            {last?.incident_id && (
              <button
                onClick={() => router.push(`/incident/${last.incident_id}`)}
                className="btn-danger"
              >
                View incident →
              </button>
            )}
          </div>

          {last && (
            <div className="mt-5 card bg-panel2 p-4">
              <div className="flex items-center justify-between">
                <span className="mono text-muted">{last.run_id}</span>
                <StatusBadge status={last.status} />
              </div>
              <div className="mt-3 grid grid-cols-3 gap-3 text-center">
                <Stat label="Latency" value={`${last.duration_ms} ms`} />
                <Stat label="Iterations" value={String(last.loop_iterations)} />
                <Stat label="Error" value={last.error_type || "—"} danger={!!last.error_type} />
              </div>
              {last.summary && (
                <p className="mt-3 border-t border-line pt-3 text-sm text-gray-300">
                  {last.summary}
                </p>
              )}
            </div>
          )}
        </section>

        {/* Live timeline */}
        <section className="card flex flex-col p-5">
          <h2 className="mb-3 text-sm font-semibold text-muted">LIVE EVENT TIMELINE</h2>
          <div className="min-h-[340px] flex-1 overflow-y-auto pr-1">
            <EventTimeline events={events} />
          </div>
        </section>
      </div>
    </main>
  );
}

function Stat({ label, value, danger }: { label: string; value: string; danger?: boolean }) {
  return (
    <div className="rounded-lg bg-panel p-2.5">
      <div className="text-[11px] uppercase tracking-wide text-muted">{label}</div>
      <div className={`mono mt-1 ${danger ? "text-danger" : "text-gray-100"}`}>{value}</div>
    </div>
  );
}
