"""A single simulated external tool: a citation formatter. It produces a
structured citation list from retrieved documents and emits a tool span."""
from __future__ import annotations

import time

from opentelemetry.trace import Status, StatusCode

from app.telemetry import conventions as conv
from app.telemetry.metrics import get_metrics
from app.telemetry.otel_setup import get_tracer


def format_citations(docs: list[dict], run_id: str) -> list[str]:
    tracer = get_tracer("blackbox.tool")
    metrics = get_metrics()
    start = time.perf_counter()
    with tracer.start_as_current_span("blackbox.tool.execute") as span:
        span.set_attribute(conv.BB_TOOL_NAME, "citation_formatter")
        span.set_attribute(conv.BB_RUN_ID, run_id)
        citations = [f"[{i+1}] {d['id']} ({d['topic']})" for i, d in enumerate(docs)]
        duration_ms = (time.perf_counter() - start) * 1000
        metrics.tool_duration.record(duration_ms, {"tool": "citation_formatter"})
        span.set_status(Status(StatusCode.OK))
        return citations
