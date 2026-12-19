import { Evidence } from "@/lib/api";

export function EvidencePanel({ evidence }: { evidence: Evidence[] }) {
  if (!evidence.length)
    return <div className="text-sm text-muted">No evidence gathered yet.</div>;
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {evidence.map((e) => {
        const breach =
          e.observed_value != null &&
          e.threshold != null &&
          e.observed_value > e.threshold;
        return (
          <div key={e.evidence_id} className="card p-4">
            <div className="flex items-center justify-between">
              <span className="mono text-accent">{e.evidence_id}</span>
              <span className="badge bg-line text-muted uppercase">{e.signal}</span>
            </div>
            <p className="mt-2 text-sm text-gray-200">{e.finding}</p>
            {e.observed_value != null && (
              <div className="mt-3 flex items-center gap-2 mono">
                <span className={breach ? "text-danger" : "text-ok"}>
                  observed {e.observed_value}
                </span>
                {e.threshold != null && (
                  <span className="text-muted">/ threshold {e.threshold}</span>
                )}
              </div>
            )}
            <div className="mt-2 mono text-[11px] text-muted truncate">
              source: {e.source} · {JSON.stringify(e.reference)}
            </div>
          </div>
        );
      })}
    </div>
  );
}
