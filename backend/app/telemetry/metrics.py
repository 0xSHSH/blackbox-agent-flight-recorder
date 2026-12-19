"""Central definition of all BlackBox metric instruments.

Metric names follow OpenTelemetry guidance (dotted namespaces, base units).
They are created once and reused everywhere.
"""
from __future__ import annotations

from functools import lru_cache

from app.telemetry.otel_setup import get_meter


class BlackBoxMetrics:
    def __init__(self) -> None:
        meter = get_meter("blackbox.metrics")

        self.agent_runs = meter.create_counter(
            "blackbox.agent.runs", unit="1", description="Total agent runs started"
        )
        self.agent_failures = meter.create_counter(
            "blackbox.agent.failures", unit="1", description="Total agent run failures"
        )
        self.agent_duration = meter.create_histogram(
            "blackbox.agent.duration", unit="ms", description="End-to-end run latency"
        )
        self.tool_duration = meter.create_histogram(
            "blackbox.tool.duration", unit="ms", description="Tool execution latency"
        )
        self.tool_errors = meter.create_counter(
            "blackbox.tool.errors", unit="1", description="Tool execution errors"
        )
        self.loop_iterations = meter.create_histogram(
            "blackbox.agent.loop_iterations", unit="1",
            description="Planner iterations per run",
        )
        self.llm_input_tokens = meter.create_counter(
            "blackbox.llm.input_tokens", unit="1", description="LLM input tokens"
        )
        self.llm_output_tokens = meter.create_counter(
            "blackbox.llm.output_tokens", unit="1", description="LLM output tokens"
        )
        self.incident_mttd = meter.create_histogram(
            "blackbox.incident.mttd", unit="ms", description="Mean time to detect"
        )
        self.incident_diagnosis_duration = meter.create_histogram(
            "blackbox.incident.diagnosis_duration", unit="ms",
            description="Time to produce a diagnosis",
        )
        self.incident_recovery_duration = meter.create_histogram(
            "blackbox.incident.recovery_duration", unit="ms",
            description="Time to recover via replay",
        )
        self.replay_success = meter.create_counter(
            "blackbox.replay.success", unit="1", description="Successful replays"
        )


@lru_cache
def get_metrics() -> BlackBoxMetrics:
    return BlackBoxMetrics()
