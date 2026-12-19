"use client";
import { StreamEvent } from "@/lib/stream";

const META: Record<string, { label: string; color: string }> = {
  "run.started": { label: "Run started", color: "text-gray-200" },
  "agent.step.started": { label: "Agent step", color: "text-muted" },
  "tool.started": { label: "Tool call", color: "text-muted" },
  "tool.timeout": { label: "Tool timeout", color: "text-danger" },
  "loop.detected": { label: "Loop detected", color: "text-danger" },
  "run.failed": { label: "Run FAILED", color: "text-danger" },
  "run.completed": { label: "Run completed", color: "text-ok" },
  "alert.received": { label: "Incident opened", color: "text-accent" },
  "investigation.started": { label: "Investigation started", color: "text-accent" },
  "evidence.found": { label: "Evidence found", color: "text-accent" },
  "diagnosis.completed": { label: "Diagnosis complete", color: "text-accent" },
  "remediation.proposed": { label: "Remediation proposed", color: "text-warn" },
  "remediation.approved": { label: "Remediation approved", color: "text-ok" },
  "replay.started": { label: "Replay started", color: "text-warn" },
  "replay.completed": { label: "Replay complete", color: "text-ok" },
};

export function EventTimeline({ events }: { events: StreamEvent[] }) {
  if (!events.length)
    return (
      <div className="flex h-full items-center justify-center text-sm text-muted">
        Live agent events will appear here.
      </div>
    );
  return (
    <ol className="space-y-2.5">
      {events.map((e, i) => {
        const m = META[e.type] || { label: e.type, color: "text-muted" };
        const detail =
          e.data.finding ||
          e.data.message ||
          e.data.root_cause ||
          (e.data.duration_ms ? `${e.data.duration_ms} ms` : "") ||
          (e.data.iterations ? `iterations=${e.data.iterations}` : "");
        return (
          <li key={i} className="flex gap-3">
            <div className="mt-1 flex flex-col items-center">
              <span className={`h-2 w-2 rounded-full bg-current ${m.color}`} />
              {i < events.length - 1 && <span className="mt-1 w-px flex-1 bg-line" />}
            </div>
            <div className="pb-1">
              <div className={`text-sm font-medium ${m.color}`}>{m.label}</div>
              {detail && <div className="mono text-muted truncate max-w-[420px]">{String(detail)}</div>}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
