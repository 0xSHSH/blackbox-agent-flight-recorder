"""Unit tests for the SigNoz MCP transport parsing and the live evidence path.

These do not need a live SigNoz: they drive the client with a fake MCP transport
that returns realistically-shaped tool payloads, and assert that:
  * the client calls the *official* SigNoz MCP tool names, and
  * the returned evidence is tagged source="signoz_mcp" with real observed values.
"""
from __future__ import annotations

import json

import httpx
import pytest

from app.investigation import mcp_client as mc
from app.investigation.mcp_client import SigNozMCPClient
from app.investigation.signoz_mcp_transport import SigNozMCPTransport


# ---------------- transport body parsing ----------------
def _resp(content_type: str, text: str) -> httpx.Response:
    return httpx.Response(200, headers={"Content-Type": content_type}, text=text)


def test_parse_json_body():
    msgs = SigNozMCPTransport._parse_body(
        _resp("application/json", json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"ok": True}})))
    assert msgs == [{"jsonrpc": "2.0", "id": 1, "result": {"ok": True}}]


def test_parse_sse_body():
    sse = ("event: message\n"
           'data: {"jsonrpc":"2.0","id":2,"result":{"v":42}}\n\n')
    msgs = SigNozMCPTransport._parse_body(_resp("text/event-stream", sse))
    assert msgs[0]["result"]["v"] == 42


def test_result_json_prefers_structured_content():
    assert SigNozMCPTransport.result_json({"structuredContent": {"a": 1}}) == {"a": 1}
    assert SigNozMCPTransport.result_json(
        {"content": [{"type": "text", "text": '{"b": 2}'}]}) == {"b": 2}


# ---------------- extractor helpers ----------------
def test_ns_to_ms_and_max_duration():
    assert mc._ns_to_ms(5_000_000_000) == 5000.0    # 5s in ns -> ms
    assert mc._ns_to_ms(4200) == 4200               # already ms
    assert mc._max_span_duration_ms(
        [{"durationNano": 5_000_000_000}, {"durationMs": 120}]) == 5000.0


def test_metric_scalar_shapes():
    assert mc._metric_scalar([{"value": 3}]) == 3.0
    assert mc._metric_scalar({"data": {"result": [{"values": [[1, 1.0], [2, 4.0]]}]}}) == 4.0


# ---------------- live MCP evidence path with a fake transport ----------------
class _FakeMCP:
    """Stand-in for SigNozMCPTransport that records calls and returns payloads."""

    calls: list[str] = []

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        _FakeMCP.calls = []
        return self

    def __exit__(self, *a):
        return False

    def call_tool(self, name, arguments):
        _FakeMCP.calls.append(name)
        if name == "signoz_search_traces":
            return {"structuredContent": {"data": [
                {"traceId": "abc123", "durationNano": 5_000_000_000, "hasError": True}]}}
        if name == "signoz_get_trace_details":
            return {"structuredContent": {"webUrl": "http://localhost:8080/trace/abc123",
                                          "spans": [{"hasError": True,
                                                     "durationNano": 5_000_000_000}]}}
        if name == "signoz_query_metrics":
            metric = arguments["metricName"]
            val = 1.0 if metric != "blackbox.agent.loop_iterations" else 5.0
            return {"structuredContent": {"data": [{"value": val}]}}
        if name == "signoz_search_logs":
            return {"structuredContent": {"data": [{"body": "TimeoutError: tool exceeded budget",
                                                    "severity_text": "ERROR"}]}}
        return {}

    @staticmethod
    def result_json(res):
        return SigNozMCPTransport.result_json(res)


def test_gather_via_mcp_uses_official_tools(monkeypatch):
    monkeypatch.setattr(mc, "SigNozMCPTransport", _FakeMCP)
    client = SigNozMCPClient()
    evidence = client._gather_via_mcp("run-1", None, "tool_timeout")

    # Official tool names were used, in the documented investigation order.
    assert "signoz_search_traces" in _FakeMCP.calls
    assert "signoz_get_trace_details" in _FakeMCP.calls
    assert "signoz_query_metrics" in _FakeMCP.calls
    assert "signoz_search_logs" in _FakeMCP.calls

    # All evidence is real MCP evidence with a quantified trace breach.
    assert evidence
    assert all(e.source == "signoz_mcp" for e in evidence)
    trace_ev = next(e for e in evidence if e.signal == "trace")
    assert trace_ev.observed_value == 5000.0          # 5s span, ns -> ms
    assert trace_ev.threshold == 2000.0               # tool_timeout_ms default
    assert trace_ev.reference["trace_id"] == "abc123"


def test_gather_via_mcp_agent_loop(monkeypatch):
    monkeypatch.setattr(mc, "SigNozMCPTransport", _FakeMCP)
    client = SigNozMCPClient()
    evidence = client._gather_via_mcp("run-2", "abc123", "agent_loop")
    loop = next(e for e in evidence
                if e.reference.get("metric") == "blackbox.agent.loop_iterations")
    assert loop.source == "signoz_mcp"
    assert loop.observed_value == 5.0
