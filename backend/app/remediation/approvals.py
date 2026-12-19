"""Approval / rejection workflow with audit trail."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.models import (ApprovalStatus, AuditEvent, Incident,
                           IncidentStatus, RemediationProposal)


def approve(session: Session, proposal: RemediationProposal, actor: str) -> None:
    proposal.status = ApprovalStatus.approved
    incident = session.get(Incident, proposal.incident_id)
    if incident:
        incident.status = IncidentStatus.remediating
    session.add(AuditEvent(entity_type="remediation", entity_id=proposal.id,
                           action="approved", actor=actor))
    session.commit()


def reject(session: Session, proposal: RemediationProposal, actor: str) -> None:
    proposal.status = ApprovalStatus.rejected
    incident = session.get(Incident, proposal.incident_id)
    if incident:
        incident.status = IncidentStatus.rejected
    session.add(AuditEvent(entity_type="remediation", entity_id=proposal.id,
                           action="rejected", actor=actor))
    session.commit()
