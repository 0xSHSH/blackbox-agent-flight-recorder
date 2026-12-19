"""Persistence helpers for investigation results."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.db.models import (AuditEvent, Evidence, Incident, IncidentStatus)
from app.investigation.diagnosis import Diagnosis


def persist_diagnosis(session: Session, incident: Incident,
                      diagnosis: Diagnosis) -> None:
    for fact, raw in zip(diagnosis.observed_facts, diagnosis.evidence):
        session.add(Evidence(
            incident_id=incident.id, signal=raw.signal, source=raw.source,
            finding=raw.finding, observed_value=raw.observed_value,
            threshold=raw.threshold, reference=raw.reference,
        ))
    incident.root_cause = diagnosis.deterministic_conclusion + " " + diagnosis.llm_explanation
    incident.confidence = diagnosis.confidence
    incident.status = IncidentStatus.diagnosed
    incident.diagnosed_at = datetime.now(timezone.utc)
    session.add(AuditEvent(entity_type="incident", entity_id=incident.id,
                           action="diagnosed",
                           detail={"confidence": diagnosis.confidence,
                                   "fault_type": diagnosis.fault_type}))
    session.commit()
