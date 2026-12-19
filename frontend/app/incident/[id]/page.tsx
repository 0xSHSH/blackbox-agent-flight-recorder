"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, Incident } from "@/lib/api";
import { EvidencePanel } from "@/components/EvidencePanel";
import { StatusBadge } from "@/components/StatusBadge";

export default function IncidentDetail({ params }: { params: { id: string } }) {
  const router = useRouter();
  const [inc, setInc] = useState<Incident | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setInc(await api.getIncident(params.id));
    } catch (e: any) {
      setError(e.message);
    }
  }, [params.id]);

  useEffect(() => {
    load();
  }, [load]);

  async function approve() {
    if (!inc?.proposal) return;
    setBusy(true);
    try {
      await api.approve(inc.proposal.id);
      router.push(`/compare/${inc.id}`);
    } catch (e: any) {
      setError(e.message);
      setBusy(false);
    }
  }

  async function reject() {
    if (!inc?.proposal) return;
    setBusy(true);
    await api.reject(inc.proposal.id);
    await load();
    setBusy(false);
  }

  if (error) return <Shell><p className="text-danger">{error}</p></Shell>;
  if (!inc) return <Shell><p className="text-muted">Loading incident…</p></Shell>;

  const dry = inc.proposal?.dry_run_output as any;

  return (
    <Shell>
      <div className="mb-6 flex items-center justify-between">
        <div>
          <Link href="/" className="text-sm text-muted hover:text-gray-200">← Console</Link>
          <h1 className="mt-1 text-xl font-bold">{inc.alert_name}</h1>
          <p className="mono text-muted">{inc.id} · run {inc.run_id}</p>
        </div>
        <StatusBadge status={inc.status} />
      </div>

      {/* Root cause */}
      <section className="card p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-muted">EVIDENCE-CITED ROOT CAUSE</h2>
          {inc.confidence != null && (
            <span className="badge bg-accent/15 text-accent">
              confidence {(inc.confidence * 100).toFixed(0)}%
            </span>
          )}
        </div>
        <p className="mt-3 text-[15px] leading-relaxed text-gray-100">
          {inc.root_cause || "Investigation pending."}
        </p>
      </section>

      {/* Evidence */}
      <section className="mt-6">
        <h2 className="mb-3 text-sm font-semibold text-muted">
          {inc.evidence.some(e => e.source === "local_snapshot") ? "EVIDENCE · LOCAL SNAPSHOT" : inc.evidence.length ? "EVIDENCE · SIGNOZ MCP" : "EVIDENCE"}
        </h2>
        <EvidencePanel evidence={inc.evidence} />
      </section>

      {/* Remediation */}
      {inc.proposal && (
        <section className="mt-6 card p-5">
          <h2 className="text-sm font-semibold text-muted">PROPOSED REMEDIATION</h2>
          <p className="mt-2 text-[15px] text-gray-100">{inc.proposal.description}</p>
          <div className="mt-3 card bg-panel2 p-4">
            <div className="text-xs font-semibold text-muted">DRY-RUN PREVIEW</div>
            <pre className="mono mt-2 overflow-x-auto text-muted">
{JSON.stringify(dry, null, 2)}
            </pre>
          </div>
          {inc.proposal.status === "pending" ? (
            <div className="mt-4 flex gap-3">
              <button onClick={approve} disabled={busy} className="btn-ok">
                {busy ? "Applying…" : "Approve & replay"}
              </button>
              <button onClick={reject} disabled={busy} className="btn-danger">
                Reject
              </button>
            </div>
          ) : (
            <p className="mt-4 text-sm text-muted">
              Proposal {inc.proposal.status}.
            </p>
          )}
        </section>
      )}
    </Shell>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return <main className="mx-auto w-full max-w-4xl px-4 py-8 sm:px-6">{children}</main>;
}
