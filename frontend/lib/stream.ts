"use client";
import { useEffect, useRef, useState } from "react";

export type StreamEvent = {
  type: string;
  data: Record<string, any>;
  ts: string;
};

export function useEventStream(active: boolean) {
  const [events, setEvents] = useState<StreamEvent[]>([]);
  const esRef = useRef<EventSource | null>(null);

  useEffect(() => {
    if (!active) return;
    const es = new EventSource("/api/stream");
    esRef.current = es;
    const types = [
      "run.started", "agent.step.started", "tool.started", "tool.timeout",
      "loop.detected", "run.failed", "run.completed", "alert.received",
      "investigation.started", "evidence.found", "diagnosis.completed",
      "remediation.proposed", "remediation.approved", "replay.started",
      "replay.completed",
    ];
    const handler = (type: string) => (e: MessageEvent) => {
      let data: Record<string, any> = {};
      try { data = JSON.parse(e.data); } catch {}
      setEvents((prev) => [...prev, { type, data, ts: data.ts || new Date().toISOString() }]);
    };
    types.forEach((t) => es.addEventListener(t, handler(t)));
    es.onerror = () => {};
    return () => es.close();
  }, [active]);

  const clear = () => setEvents([]);
  return { events, clear };
}
