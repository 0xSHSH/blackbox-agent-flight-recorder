"""Diagnosis engine. Produces an evidence-cited root cause.

The output strictly separates:
  - observed_facts        (from SigNoz evidence)
  - deterministic_conclusion (from rule-based detectors)
  - llm_explanation       (natural-language summary, grounded in the evidence)
  - proposed_action       (chosen deterministically by fault type)

The LLM only *explains* facts it is given; it cannot introduce a root cause not
present in the evidence.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from opentelemetry.trace import Status, StatusCode

from app.agent.llm_client import LLMClient
from app.investigation.detectors import Detection, detect
from app.investigation.mcp_client import RawEvidence, SigNozMCPClient
from app.telemetry.metrics import get_metrics
from app.telemetry.otel_setup import get_tracer


@dataclass
class Diagnosis:
    fault_type: str
    observed_facts: list[dict]
    deterministic_conclusion: str
    llm_explanation: str
    proposed_action_key: str
    confidence: float
    evidence: list[RawEvidence] = field(default_factory=list)


_REMEDIATION_BY_FAULT = {
    "tool_timeout": "switch_to_local_fallback",
    "agent_loop": "enforce_max_iterations",
}


class DiagnosisEngine:
    def __init__(self) -> None:
        self._mcp = SigNozMCPClient()
        self._llm = LLMClient()

    def investigate(self, run_id: str, trace_id: str | None, fault_type: str,
                    local_snapshot: dict) -> Diagnosis:
        tracer = get_tracer("blackbox.investigation")
        metrics = get_metrics()
        start = time.perf_counter()

        with tracer.start_as_current_span("blackbox.investigation.run") as span:
            span.set_attribute("blackbox.run_id", run_id)
            span.set_attribute("blackbox.fault_type", fault_type)

            evidence = self._mcp.gather(run_id, trace_id, fault_type, local_snapshot)
            span.set_attribute("blackbox.evidence_count", len(evidence))

            detection: Detection = detect(fault_type, evidence)

            facts = [{
                "evidence_id": f"EV-{i+1:03d}",
                "signal": e.signal,
                "source": e.source,
                "finding": e.finding,
                "observed_value": e.observed_value,
                "threshold": e.threshold,
                "reference": e.reference,
            } for i, e in enumerate(evidence)]

            explanation = self._explain(fault_type, facts, detection, run_id)

            # Confidence: high when a threshold breach is quantified.
            breaching = [f for f in facts if f["observed_value"] and f["threshold"] is not None
                         and f["observed_value"] > f["threshold"]]
            confidence = 0.95 if breaching else 0.6

            diagnosis_ms = (time.perf_counter() - start) * 1000
            metrics.incident_diagnosis_duration.record(diagnosis_ms,
                                                        {"fault_type": fault_type})
            span.set_attribute("blackbox.confidence", confidence)
            span.set_status(Status(StatusCode.OK))

            return Diagnosis(
                fault_type=fault_type,
                observed_facts=facts,
                deterministic_conclusion=detection.deterministic_conclusion,
                llm_explanation=explanation,
                proposed_action_key=_REMEDIATION_BY_FAULT.get(fault_type,
                                                              "enforce_max_iterations"),
                confidence=confidence,
                evidence=evidence,
            )

    def _explain(self, fault_type: str, facts: list[dict], detection: Detection,
                 run_id: str) -> str:
        bullet = "\n".join(
            f"- {f['evidence_id']} ({f['signal']}): {f['finding']}"
            f" [observed={f['observed_value']}, threshold={f['threshold']}]"
            for f in facts)
        prompt = (
            "You are an SRE assistant. Explain the incident root cause in 2-3 "
            "sentences using ONLY the evidence below. Do not invent causes.\n"
            f"Deterministic conclusion: {detection.deterministic_conclusion}\n"
            f"Evidence:\n{bullet}"
        )
        result = self._llm.generate(prompt, run_id, operation="diagnose")
        if result.offline and facts:
            fact = facts[detection.triggering_evidence_index]
            return f"See {fact['evidence_id']} from {fact['source']} for the recorded values."
        return result.text
