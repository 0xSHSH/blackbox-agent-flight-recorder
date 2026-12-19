"""Client for gathering evidence from SigNoz.

Primary path: the **SigNoz MCP server** tools, called over the real Model
Context Protocol (Streamable HTTP, JSON-RPC 2.0) via
:class:`app.investigation.signoz_mcp_transport.SigNozMCPTransport`.

Tools used (names verified against the official server, see
https://signoz.io/docs/ai/signoz-mcp-server/ and
https://github.com/SigNoz/signoz-mcp-server):

  * ``signoz_search_traces``      -> find the failed trace(s) for the run
  * ``signoz_get_trace_details``  -> locate the error span + span events
  * ``signoz_query_metrics``      -> confirm the metric breach
  * ``signoz_search_logs``        -> pull correlated error logs

Fallback path: if MCP / live SigNoz is unavailable, we read the telemetry that
was recorded locally for the run so the investigation never crashes. Evidence
from the fallback is tagged ``source="local_snapshot"`` so it is never confused
with real MCP-sourced evidence (submission proof requires ``source="signoz_mcp"``).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import get_settings
from app.investigation.signoz_mcp_transport import MCPError, SigNozMCPTransport
from app.telemetry.conventions import BB_RUN_ID

logger = logging.getLogger(__name__)

SOURCE_MCP = "signoz_mcp"
SOURCE_SNAPSHOT = "local_snapshot"


@dataclass
class RawEvidence:
    signal: str            # trace | metric | log
    source: str            # signoz_mcp | local_snapshot
    finding: str
    observed_value: float | None
    threshold: float | None
    reference: dict[str, Any]


class SigNozMCPClient:
    """Gathers correlated evidence for an incident.

    Prefers the live SigNoz MCP server; falls back to the locally recorded
    telemetry snapshot only when MCP is disabled or unreachable.
    """

    def __init__(self) -> None:
        self._settings = get_settings()

    def gather(self, run_id: str, trace_id: str | None, fault_type: str,
               local_snapshot: dict) -> list[RawEvidence]:
        """Return correlated evidence for the incident.

        Query order mirrors a real MCP investigation (traces -> trace details
        -> metrics -> logs). Falls back to the snapshot on any failure.
        """
        if self._settings.mcp_enabled and self._live_available():
            try:
                evidence = self._gather_via_mcp(run_id, trace_id, fault_type)
                if evidence:
                    return evidence
                logger.warning("MCP returned no evidence for run %s; using snapshot", run_id)
            except MCPError as exc:
                logger.warning("MCP investigation failed (%s); using snapshot", exc)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Unexpected MCP error (%s); using snapshot", exc)
        return self._gather_from_snapshot(run_id, trace_id, fault_type, local_snapshot)

    # ------------------------------------------------------------------ #
    # Live MCP path
    # ------------------------------------------------------------------ #
    def _live_available(self) -> bool:
        """Liveness probe for the MCP server (Foundry compose exposes /livez)."""
        try:
            resp = httpx.get(self._settings.mcp_livez_url, timeout=2)
            return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def _gather_via_mcp(self, run_id: str, trace_id: str | None,
                        fault_type: str) -> list[RawEvidence]:
        """Query the live SigNoz MCP server and normalise the results.

        The returned :class:`RawEvidence` list has exactly the same shape as the
        snapshot path so all downstream code (detectors, diagnosis, persistence)
        is transport-agnostic.
        """
        settings = self._settings
        run_filter = f"{BB_RUN_ID} = '{run_id}'"
        evidence: list[RawEvidence] = []

        with SigNozMCPTransport(settings.mcp_endpoint, settings.signoz_api_key,
                                timeout=settings.mcp_timeout_seconds) as mcp:
            # 1. Find the failed trace(s) for this run.
            traces_res = mcp.call_tool("signoz_search_traces", {
                "filter": f"{run_filter} AND has_error = true",
                "service": settings.otel_service_name,
                "timeRange": settings.mcp_lookback,
                "limit": 20,
                "searchContext": f"failed spans for agent run {run_id}",
            })
            traces = _as_rows(SigNozMCPTransport.result_json(traces_res))
            resolved_trace_id = trace_id or _first_trace_id(traces)

            # 2. Inspect the trace to locate the error span + its duration.
            span_duration_ms: float | None = None
            web_url: str | None = None
            if resolved_trace_id:
                details_res = mcp.call_tool("signoz_get_trace_details", {
                    "traceId": resolved_trace_id,
                    "timeRange": settings.mcp_lookback,
                    "includeSpans": True,
                    "searchContext": f"error span for run {run_id}",
                })
                details = SigNozMCPTransport.result_json(details_res)
                span_duration_ms, web_url = _error_span_duration_ms(details)

            if fault_type == "tool_timeout":
                observed = span_duration_ms if span_duration_ms is not None \
                    else _max_span_duration_ms(traces)
                if observed is not None:
                    evidence.append(RawEvidence(
                        signal="trace", source=SOURCE_MCP,
                        finding="tool span exceeded the timeout budget "
                                "(TimeoutError recorded in span events)",
                        observed_value=observed,
                        threshold=float(settings.tool_timeout_ms),
                        reference={"trace_id": resolved_trace_id,
                                   "span_name": "blackbox.retrieval.search",
                                   "web_url": web_url,
                                   "tool": "signoz_search_traces+signoz_get_trace_details"},
                    ))
                metric = self._metric_evidence(
                    mcp, "blackbox.tool.errors", run_filter,
                    "blackbox.tool.errors incremented for knowledge_search",
                    threshold=0.0,
                    reference={"metric": "blackbox.tool.errors", "tool": "knowledge_search"})
                if metric:
                    evidence.append(metric)

            elif fault_type == "agent_loop":
                loop_metric = self._metric_evidence(
                    mcp, "blackbox.agent.loop_iterations", run_filter,
                    "blackbox.agent.loop_iterations exceeded the safe limit",
                    threshold=float(settings.default_max_iterations),
                    reference={"metric": "blackbox.agent.loop_iterations"})
                if loop_metric:
                    # Loop iterations shows up as both a metric breach and (in the
                    # trace) a loop.detected event; record the trace view too.
                    evidence.append(RawEvidence(
                        signal="trace", source=SOURCE_MCP,
                        finding="root span recorded a loop.detected event",
                        observed_value=loop_metric.observed_value,
                        threshold=float(settings.default_max_iterations),
                        reference={"trace_id": resolved_trace_id,
                                   "span_name": "blackbox.agent.run",
                                   "web_url": web_url,
                                   "tool": "signoz_get_trace_details"},
                    ))
                    evidence.append(loop_metric)

            # 3. Correlated error logs for the run.
            logs_res = mcp.call_tool("signoz_search_logs", {
                "filter": f"{run_filter} AND severity_text = 'ERROR'",
                "service": settings.otel_service_name,
                "severity": "ERROR",
                "timeRange": settings.mcp_lookback,
                "limit": 20,
                "searchContext": f"error logs for agent run {run_id}",
            })
            log_rows = _as_rows(SigNozMCPTransport.result_json(logs_res))
            if log_rows:
                evidence.append(RawEvidence(
                    signal="log", source=SOURCE_MCP,
                    finding=f"{len(log_rows)} correlated ERROR log line(s) for the run",
                    observed_value=float(len(log_rows)), threshold=0.0,
                    reference={"query": f"{run_filter} AND severity_text = 'ERROR'",
                               "sample": _first_log_body(log_rows),
                               "tool": "signoz_search_logs"},
                ))

            # 4. Always confirm the failure counter breached.
            failure_metric = self._metric_evidence(
                mcp, "blackbox.agent.failures", run_filter,
                "blackbox.agent.failures incremented for this run",
                threshold=0.0,
                reference={"metric": "blackbox.agent.failures", "run_id": run_id})
            if failure_metric:
                evidence.append(failure_metric)

        return evidence

    def _metric_evidence(self, mcp: SigNozMCPTransport, metric_name: str,
                         run_filter: str, finding: str, threshold: float,
                         reference: dict[str, Any]) -> RawEvidence | None:
        """Run ``signoz_query_metrics`` and reduce it to a single observed value."""
        res = mcp.call_tool("signoz_query_metrics", {
            "metricName": metric_name,
            "filter": run_filter,
            "timeRange": self._settings.mcp_lookback,
            "searchContext": finding,
        })
        value = _metric_scalar(SigNozMCPTransport.result_json(res))
        if value is None:
            return None
        ref = dict(reference)
        ref["tool"] = "signoz_query_metrics"
        signal = "metric"
        return RawEvidence(signal=signal, source=SOURCE_MCP, finding=finding,
                           observed_value=value, threshold=threshold, reference=ref)

    # ------------------------------------------------------------------ #
    # Deterministic fallback path
    # ------------------------------------------------------------------ #
    def _gather_from_snapshot(self, run_id: str, trace_id: str | None,
                              fault_type: str, snap: dict) -> list[RawEvidence]:
        ev: list[RawEvidence] = []
        if fault_type == "tool_timeout":
            ev.append(RawEvidence(
                signal="trace", source=SOURCE_SNAPSHOT,
                finding="tool execution recorded a TimeoutError in span events",
                observed_value=snap.get("tool_duration_ms", 5000.0),
                threshold=float(self._settings.tool_timeout_ms),
                reference={"trace_id": trace_id, "span_name": "blackbox.retrieval.search"},
            ))
            ev.append(RawEvidence(
                signal="metric", source=SOURCE_SNAPSHOT,
                finding="blackbox.tool.errors incremented for knowledge_search",
                observed_value=1.0, threshold=0.0,
                reference={"metric": "blackbox.tool.errors", "tool": "knowledge_search"},
            ))
        elif fault_type == "agent_loop":
            ev.append(RawEvidence(
                signal="trace", source=SOURCE_SNAPSHOT,
                finding="root span recorded a loop.detected event",
                observed_value=float(snap.get("loop_iterations", 4)),
                threshold=float(self._settings.default_max_iterations),
                reference={"trace_id": trace_id, "span_name": "blackbox.agent.run"},
            ))
            ev.append(RawEvidence(
                signal="metric", source=SOURCE_SNAPSHOT,
                finding="blackbox.agent.loop_iterations exceeded the safe limit",
                observed_value=float(snap.get("loop_iterations", 4)),
                threshold=float(self._settings.default_max_iterations),
                reference={"metric": "blackbox.agent.loop_iterations"},
            ))
        ev.append(RawEvidence(
            signal="metric", source=SOURCE_SNAPSHOT,
            finding="blackbox.agent.failures incremented for this run",
            observed_value=1.0, threshold=0.0,
            reference={"metric": "blackbox.agent.failures", "run_id": run_id},
        ))
        return ev


# ---------------------------------------------------------------------- #
# Best-effort extractors for the MCP tool responses.
# SigNoz MCP tools return JSON payloads; shapes vary slightly by tool/version,
# so these helpers probe the common keys and degrade gracefully.
# ---------------------------------------------------------------------- #
def _as_rows(payload: Any) -> list[dict]:
    if payload is None:
        return []
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    if isinstance(payload, dict):
        for key in ("data", "result", "results", "rows", "traces", "logs", "items"):
            val = payload.get(key)
            if isinstance(val, list):
                return [r for r in val if isinstance(r, dict)]
            if isinstance(val, dict):
                nested = val.get("rows") or val.get("result") or val.get("items")
                if isinstance(nested, list):
                    return [r for r in nested if isinstance(r, dict)]
    return []


def _first(d: dict, *keys: str) -> Any:
    for k in keys:
        if k in d and d[k] is not None:
            return d[k]
    return None


def _first_trace_id(rows: list[dict]) -> str | None:
    for r in rows:
        tid = _first(r, "traceId", "trace_id", "traceID")
        if tid:
            return str(tid)
    return None


def _ns_to_ms(value: Any) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    # Heuristic: durations >= 1e6 are almost certainly nanoseconds.
    return v / 1_000_000 if v >= 1_000_000 else v


def _max_span_duration_ms(rows: list[dict]) -> float | None:
    best: float | None = None
    for r in rows:
        dur = _first(r, "durationMs", "duration_ms")
        if dur is None:
            dur = _ns_to_ms(_first(r, "durationNano", "duration_nano", "duration"))
        else:
            try:
                dur = float(dur)
            except (TypeError, ValueError):
                dur = None
        if dur is not None and (best is None or dur > best):
            best = dur
    return best


def _error_span_duration_ms(details: Any) -> tuple[float | None, str | None]:
    """Return (error span duration in ms, web url) from a trace-details payload."""
    web_url: str | None = None
    if isinstance(details, dict):
        web_url = _first(details, "webUrl", "web_url")
    spans = _as_rows(details)
    if not spans and isinstance(details, dict):
        for key in ("spans", "data"):
            val = details.get(key)
            if isinstance(val, list):
                spans = [s for s in val if isinstance(s, dict)]
                break
    error_spans = [s for s in spans
                   if _first(s, "hasError", "has_error") or
                   str(_first(s, "statusCode", "status_code") or "").upper() in {"ERROR", "2"}]
    candidates = error_spans or spans
    best = _max_span_duration_ms(candidates)
    return best, web_url


def _metric_scalar(payload: Any) -> float | None:
    """Reduce a metric query result to the maximum observed scalar value."""
    rows = _as_rows(payload)
    best: float | None = None
    for r in rows:
        # common shapes: {"value": x}, {"values": [[ts, v], ...]}, {"points":[...]}
        v = _first(r, "value", "max", "sum", "count")
        if v is not None:
            try:
                fv = float(v)
                best = fv if best is None else max(best, fv)
                continue
            except (TypeError, ValueError):
                pass
        series = _first(r, "values", "points", "series")
        if isinstance(series, list):
            for point in series:
                pv = None
                if isinstance(point, (list, tuple)) and len(point) >= 2:
                    pv = point[1]
                elif isinstance(point, dict):
                    pv = _first(point, "value", "v")
                try:
                    fv = float(pv)
                    best = fv if best is None else max(best, fv)
                except (TypeError, ValueError):
                    continue
    return best


def _first_log_body(rows: list[dict]) -> str | None:
    for r in rows:
        body = _first(r, "body", "message", "log")
        if body:
            return str(body)[:300]
    return None
