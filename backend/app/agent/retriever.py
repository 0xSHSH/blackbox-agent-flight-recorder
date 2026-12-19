"""Deterministic local retriever over a bundled JSON knowledge base.

There is no vector database and no network access: retrieval is a simple,
repeatable keyword scorer. This keeps the demo 100% reproducible while still
producing a real `blackbox.retrieval.search` span.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from opentelemetry.trace import Status, StatusCode

from app.config import get_settings
from app.faults.injector import FaultMode, maybe_inject_tool_timeout
from app.telemetry import conventions as conv
from app.telemetry.metrics import get_metrics
from app.telemetry.otel_setup import get_tracer

_KB_PATH = Path(__file__).parent / "knowledge_base.json"


class Retriever:
    def __init__(self) -> None:
        data = json.loads(_KB_PATH.read_text())
        self._docs = data["documents"]

    def search(self, query: str, fault_mode: str | None, run_id: str) -> list[dict]:
        tracer = get_tracer("blackbox.retrieval")
        metrics = get_metrics()
        start = time.perf_counter()

        with tracer.start_as_current_span("blackbox.retrieval.search") as span:
            span.set_attribute(conv.BB_TOOL_NAME, "knowledge_search")
            span.set_attribute(conv.BB_SEARCH_QUERY, query[:120])
            span.set_attribute(conv.BB_RUN_ID, run_id)
            try:
                # Fault hook: deterministically raise a timeout when requested.
                maybe_inject_tool_timeout(fault_mode, tool_name="knowledge_search")

                terms = {t.lower() for t in query.split() if len(t) > 2}
                scored = []
                for doc in self._docs:
                    hay = (doc["topic"] + " " + doc["text"]).lower()
                    score = sum(1 for t in terms if t in hay)
                    if score:
                        scored.append((score, doc))
                scored.sort(key=lambda x: x[0], reverse=True)
                results = [d for _, d in scored[:3]] or self._docs[:1]

                span.set_attribute(conv.BB_DOC_COUNT, len(results))
                duration_ms = (time.perf_counter() - start) * 1000
                metrics.tool_duration.record(duration_ms, {"tool": "knowledge_search"})
                span.set_status(Status(StatusCode.OK))
                return results
            except TimeoutError as exc:
                duration_ms = (time.perf_counter() - start) * 1000
                metrics.tool_duration.record(duration_ms, {"tool": "knowledge_search"})
                metrics.tool_errors.add(1, {"tool": "knowledge_search", "error": "timeout"})
                span.record_exception(exc)
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                raise
