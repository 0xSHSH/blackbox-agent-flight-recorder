"""Replay engine: re-runs the failed workflow with the approved remediation
patch applied, then records before/after metrics."""
from __future__ import annotations

import time
from datetime import datetime, timezone

from opentelemetry.trace import Status, StatusCode
from sqlalchemy.orm import Session

from app.agent.orchestrator import AgentOrchestrator
from app.db.models import (AuditEvent, Incident, IncidentStatus,
                           RemediationProposal, Replay, Run, RunStatus)
from app.events import bus
from app.telemetry.metrics import get_metrics
from app.telemetry.otel_setup import get_tracer


class ReplayEngine:
    def __init__(self) -> None:
        self._orchestrator = AgentOrchestrator()

    def replay(self, session: Session, incident: Incident,
               proposal: RemediationProposal) -> Replay:
        tracer = get_tracer("blackbox.replay")
        metrics = get_metrics()
        original = session.get(Run, incident.run_id)
        assert original is not None

        incident.status = IncidentStatus.replaying
        session.commit()
        bus.publish_sync("replay.started", incident_id=incident.id,
                         original_run_id=original.id)

        patch = proposal.config_patch or {}
        start = time.perf_counter()
        with tracer.start_as_current_span("blackbox.replay.run") as span:
            span.set_attribute("blackbox.incident_id", incident.id)
            span.set_attribute("blackbox.original_run_id", original.id)
            outcome = self._orchestrator.run(
                session=session, goal=original.goal,
                fault_mode=patch.get("fault_mode"),
                max_iterations=patch.get("max_iterations"),
                is_replay=True,
            )
            span.set_attribute("blackbox.replay_run_id", outcome.run_id)
            span.set_attribute("blackbox.replay_status", outcome.status)
            span.set_status(Status(StatusCode.OK))

        recovery_ms = (time.perf_counter() - start) * 1000
        metrics.incident_recovery_duration.record(recovery_ms,
                                                   {"fault_type": incident.fault_type})
        success = outcome.status == RunStatus.success.value
        if success:
            metrics.replay_success.add(1, {"fault_type": incident.fault_type})

        replay = Replay(
            original_run_id=original.id, new_run_id=outcome.run_id,
            incident_id=incident.id, success=success,
            before_duration_ms=original.duration_ms,
            after_duration_ms=outcome.duration_ms,
        )
        session.add(replay)
        incident.status = IncidentStatus.resolved if success else IncidentStatus.open
        incident.resolved_at = datetime.now(timezone.utc) if success else None
        session.add(AuditEvent(entity_type="incident", entity_id=incident.id,
                               action="replayed",
                               detail={"success": success,
                                       "new_run_id": outcome.run_id}))
        session.commit()
        session.refresh(replay)

        bus.publish_sync("replay.completed", incident_id=incident.id,
                         success=success, new_run_id=outcome.run_id,
                         before_ms=round(original.duration_ms or 0, 1),
                         after_ms=round(outcome.duration_ms, 1))
        return replay
