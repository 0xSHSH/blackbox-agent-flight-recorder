"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/StatusBadge";

export default function Compare({ params }: { params: { id: string } }) {
  const [cmp, setCmp] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.comparison(params.id).then(setCmp).catch((e) => setError(e.message));
  }, [params.id]);

  if (error) return <Shell><p className="text-danger">{error}</p></Shell>;
  if (!cmp) return <Shell><p className="text-muted">Loading comparison…</p></Shell>;

  const before = cmp.before;
  const after = cmp.after;
  const latDelta =
    after && before?.duration_ms
      ? Math.round(before.duration_ms - after.duration_ms)
      : 0;

  return (
    <Shell>
      <Link href="/" className="text-sm text-muted hover:text-gray-200">← Console</Link>
      <div className="mt-2 mb-6 flex items-center gap-3">
        <h1 className="text-xl font-bold">Before / After</h1>
        {cmp.recovered ? (
          <span className="badge bg-ok/15 text-ok">Recovered ✓</span>
        ) : (
          <span className="badge bg-danger/15 text-danger">Not recovered</span>
        )}
      </div>

      <div className="grid gap-5 md:grid-cols-2">
        <RunCard title="Failed run" data={before} tone="danger" />
        <RunCard title="Replayed run" data={after} tone="ok" />
      </div>

      <section className="mt-6 card p-5">
        <h2 className="text-sm font-semibold text-muted">MEASURABLE IMPROVEMENT</h2>
        <div className="mt-3 grid grid-cols-2 gap-4 sm:grid-cols-3">
          <Delta label="Latency reduced" value={`${latDelta} ms`} good={latDelta >= 0} />
          <Delta
            label="Errors"
            value={`${before?.error_type || "—"} → ${after?.error_type || "none"}`}
            good={!after?.error_type}
          />
          <Delta
            label="Iterations"
            value={`${before?.loop_iterations} → ${after?.loop_iterations ?? "—"}`}
            good
          />
        </div>
      </section>

      <p className="mt-6 rounded-lg border border-accent/30 bg-accent/5 p-4 text-sm text-gray-200">
        <b className="text-accent">Replay scope</b> · The approved settings apply only to this replay.
        <Link className="ml-2 underline" href={`/incident/${params.id}`}>Review incident evidence</Link>
      </p>
    </Shell>
  );
}

function RunCard({ title, data, tone }: { title: string; data: any; tone: "ok" | "danger" }) {
  if (!data) return <div className="card p-5 text-muted">No data.</div>;
  return (
    <div className={`card p-5 ${tone === "danger" ? "border-danger/30" : "border-ok/30"}`}>
      <div className="flex items-center justify-between">
        <h3 className="font-semibold">{title}</h3>
        <StatusBadge status={data.status} />
      </div>
      <dl className="mt-4 space-y-2 mono">
        <Row k="run_id" v={data.run_id} />
        <Row k="duration" v={`${Math.round(data.duration_ms)} ms`} />
        <Row k="iterations" v={data.loop_iterations} />
        <Row k="error" v={data.error_type || "none"} />
      </dl>
    </div>
  );
}

function Row({ k, v }: { k: string; v: any }) {
  return (
    <div className="flex justify-between border-b border-line pb-1.5">
      <span className="text-muted">{k}</span>
      <span className="text-gray-100">{String(v)}</span>
    </div>
  );
}

function Delta({ label, value, good }: { label: string; value: string; good: boolean }) {
  return (
    <div className="rounded-lg bg-panel2 p-3">
      <div className="text-[11px] uppercase tracking-wide text-muted">{label}</div>
      <div className={`mono mt-1 ${good ? "text-ok" : "text-danger"}`}>{value}</div>
    </div>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return <main className="mx-auto w-full max-w-5xl px-4 py-8 sm:px-6">{children}</main>;
}
