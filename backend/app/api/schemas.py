"""Pydantic request/response schemas."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class RunRequest(BaseModel):
    goal: str = Field(..., min_length=3, max_length=500)
    fault_mode: Optional[str] = Field(
        default=None, description="none | tool_timeout | agent_loop")


class RunResponse(BaseModel):
    run_id: str
    status: str
    trace_id: Optional[str]
    duration_ms: float
    loop_iterations: int
    summary: Optional[str]
    error_type: Optional[str]
    incident_id: Optional[str] = None


class RunListItem(BaseModel):
    id: str
    goal: str
    status: str
    fault_mode: Optional[str]
    duration_ms: Optional[float]
    is_replay: bool
    created_at: str


class SigNozAlertItem(BaseModel):
    """A single alert entry inside the Alertmanager-style webhook body."""
    status: Optional[str] = None            # "firing" | "resolved"
    labels: dict[str, Any] = Field(default_factory=dict)
    annotations: dict[str, Any] = Field(default_factory=dict)
    fingerprint: Optional[str] = None
    startsAt: Optional[str] = None
    endsAt: Optional[str] = None


class SigNozAlertPayload(BaseModel):
    """SigNoz alert webhook body (Alertmanager-compatible).

    SigNoz posts an Alertmanager-shaped envelope: a top-level ``status`` and
    ``groupKey`` plus per-alert ``labels``/``annotations``/``fingerprint``.
    BlackBox passes ``run_id`` and ``fault_type`` through the alert labels.
    """
    alert: Optional[str] = None
    status: Optional[str] = None                    # group status: firing | resolved
    groupKey: Optional[str] = None
    receiver: Optional[str] = None
    groupLabels: dict[str, Any] = Field(default_factory=dict)
    commonLabels: dict[str, Any] = Field(default_factory=dict)
    commonAnnotations: dict[str, Any] = Field(default_factory=dict)
    alerts: list[SigNozAlertItem] = Field(default_factory=list)


class EvidenceOut(BaseModel):
    evidence_id: str
    signal: str
    source: str
    finding: str
    observed_value: Optional[float]
    threshold: Optional[float]
    reference: dict[str, Any]


class IncidentOut(BaseModel):
    id: str
    run_id: str
    alert_name: str
    fault_type: str
    status: str
    root_cause: Optional[str]
    confidence: Optional[float]
    evidence: list[EvidenceOut] = []
    proposal: Optional[dict[str, Any]] = None


class ApprovalRequest(BaseModel):
    actor: str = "demo-user"
