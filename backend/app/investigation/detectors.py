"""Deterministic detectors. The LLM is NEVER the only detector: every incident
is first classified by explicit rules over telemetry evidence."""
from __future__ import annotations

from dataclasses import dataclass

from app.investigation.mcp_client import RawEvidence


@dataclass
class Detection:
    fault_type: str
    deterministic_conclusion: str
    triggering_evidence_index: int


def detect(fault_type: str, evidence: list[RawEvidence]) -> Detection:
    """Map evidence to a deterministic conclusion.

    Rules:
      - tool_timeout: a trace span breaches the tool duration threshold.
      - agent_loop: loop_iterations exceeds the configured maximum.
    False positives are avoided by requiring the observed value to strictly
    exceed the recorded threshold before concluding.
    """
    for idx, e in enumerate(evidence):
        if fault_type == "tool_timeout" and e.signal == "trace" \
                and e.observed_value and e.threshold is not None \
                and e.observed_value > e.threshold:
            return Detection(
                fault_type="tool_timeout",
                deterministic_conclusion=(
                    f"Tool latency {e.observed_value:.0f}ms exceeded the "
                    f"{e.threshold:.0f}ms budget."),
                triggering_evidence_index=idx,
            )
        if fault_type == "agent_loop" and e.signal == "metric" \
                and "loop_iterations" in e.reference.get("metric", "") \
                and e.observed_value and e.threshold is not None \
                and e.observed_value > e.threshold:
            return Detection(
                fault_type="agent_loop",
                deterministic_conclusion=(
                    f"Planner ran {e.observed_value:.0f} iterations, exceeding the "
                    f"limit of {e.threshold:.0f}."),
                triggering_evidence_index=idx,
            )
    # Default deterministic conclusion from the failure metric.
    return Detection(
        fault_type=fault_type,
        deterministic_conclusion="Run failed; failure metric incremented.",
        triggering_evidence_index=max(0, len(evidence) - 1),
    )
