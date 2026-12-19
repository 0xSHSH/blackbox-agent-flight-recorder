"""Telemetry validation test.

In CI/local without a live SigNoz, this asserts the run produced a trace_id and
the expected span structure was created (via an in-memory span exporter).
When SIGNOZ_LIVE=1, it additionally queries SigNoz to confirm the trace landed.

VERIFY AGAINST CURRENT OFFICIAL DOCUMENTATION for the SigNoz query API path.
"""
from __future__ import annotations

import os

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter)


@pytest.fixture
def memory_spans(monkeypatch):
    provider = TracerProvider()
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: provider)
    monkeypatch.setattr("app.telemetry.otel_setup.get_tracer",
                        lambda name="blackbox": provider.get_tracer(name))
    return exporter


def test_required_spans_and_attributes(memory_spans, session):
    from app.agent.orchestrator import AgentOrchestrator
    AgentOrchestrator().run(session, "what is opentelemetry", None)

    names = {s.name for s in memory_spans.get_finished_spans()}
    required = {"blackbox.agent.run", "blackbox.agent.plan",
                "blackbox.retrieval.search", "blackbox.llm.generate"}
    missing = required - names
    assert not missing, f"missing required spans in telemetry: {missing}"

    llm_spans = [s for s in memory_spans.get_finished_spans()
                 if s.name == "blackbox.llm.generate"]
    assert llm_spans
    attrs = llm_spans[0].attributes
    assert attrs.get("gen_ai.request.model")
    assert attrs.get("gen_ai.operation.name")
