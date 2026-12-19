"""Safety model for remediation.

Rules:
  - Every remediation requires explicit human approval (no auto-apply).
  - A dry-run preview is produced before approval.
  - Idempotency keys prevent double application.
  - Confidence threshold: proposals below 0.5 are flagged for extra caution.
  - Audit log records every state transition.
"""
from __future__ import annotations

import time

from sqlalchemy.orm import Session

from app.db.models import (AuditEvent, Incident, IncidentStatus,
                           RemediationProposal)
from app.investigation.diagnosis import Diagnosis
from app.remediation.actions import get_action

MIN_CONFIDENCE = 0.5


def propose(session: Session, incident: Incident,
            diagnosis: Diagnosis) -> RemediationProposal:
    action = get_action(diagnosis.proposed_action_key)
    idem = f"{incident.id}:{action.key}"

    existing = (session.query(RemediationProposal)
                .filter_by(idempotency_key=idem).one_or_none())
    if existing:
        return existing

    dry_run = {
        "action": action.key,
        "will_apply": action.config_patch,
        "expected_effect": _expected_effect(diagnosis.fault_type),
        "blast_radius": "single replay run",
        "requires_approval": True,
        "confidence": diagnosis.confidence,
        "low_confidence": diagnosis.confidence < MIN_CONFIDENCE,
    }
    proposal = RemediationProposal(
        incident_id=incident.id, action_key=action.key,
        description=action.description, dry_run_output=dry_run,
        config_patch=action.config_patch, idempotency_key=idem,
    )
    incident.status = IncidentStatus.awaiting_approval
    session.add(proposal)
    session.add(AuditEvent(entity_type="remediation", entity_id=incident.id,
                           action="proposed", detail={"action": action.key}))
    session.commit()
    session.refresh(proposal)
    return proposal


def _expected_effect(fault_type: str) -> str:
    if fault_type == "tool_timeout":
        return "Retrieval served from local cache; tool latency returns under budget."
    return "Planner terminates after 2 iterations; loop cannot recur."
