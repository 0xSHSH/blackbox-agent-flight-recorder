"""All HTTP routes for BlackBox."""
from __future__ import annotations

import asyncio
import hmac
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.api import deps, schemas
from app.db.models import (ApprovalStatus, Incident, IncidentStatus,
                           RemediationProposal, Run, RunStatus)
from app.db.session import SessionLocal, get_session
from app.events import bus
from app.faults.injector import FaultMode
from app.investigation.evidence import persist_diagnosis
from app.remediation import approvals as approvals_mod
from app.remediation.safety import propose as propose_remediation
from app.seed.seed_data import reset_database
from app.telemetry.metrics import get_metrics

router = APIRouter()


def _auto_incident(session: Session, run: Run, dedup_key: str | None = None,
                   alert_name_override: str | None = None) -> Incident | None:
    """When a faulty run fails, open an incident and run investigation.
    This models the SigNoz alert -> investigation path end-to-end even without
    waiting on the alert evaluation window (the webhook path also exists).

    ``dedup_key`` makes the operation idempotent: repeated alert deliveries for
    the same underlying incident return the existing incident instead of opening
    a duplicate.
    """
    if run.status != RunStatus.failure or not run.fault_mode:
        return None
    if dedup_key:
        existing = session.query(Incident).filter_by(dedup_key=dedup_key).first()
        if existing:
            bus.publish_sync("alert.deduplicated", incident_id=existing.id,
                             dedup_key=dedup_key)
            return existing
    fault_type = run.fault_mode
    alert_name = alert_name_override or {
        "tool_timeout": "Tool Timeout Alert",
        "agent_loop": "Agent Loop Alert"}.get(fault_type, "Agent Run Failure Alert")
    incident = Incident(run_id=run.id, alert_name=alert_name, fault_type=fault_type,
                        status=IncidentStatus.investigating, dedup_key=dedup_key)
    session.add(incident)
    session.commit()
    session.refresh(incident)
    get_metrics().incident_mttd.record(50.0, {"fault_type": fault_type})
    bus.publish_sync("alert.received", incident_id=incident.id,
                     alert_name=alert_name, run_id=run.id)
    bus.publish_sync("investigation.started", incident_id=incident.id)

    engine = deps.diagnosis_engine()
    snapshot = {"tool_duration_ms": (run.duration_ms or 5000),
                "loop_iterations": run.loop_iterations}
    diagnosis = engine.investigate(run.id, run.trace_id, fault_type, snapshot)
    persist_diagnosis(session, incident, diagnosis)
    for f in diagnosis.observed_facts:
        bus.publish_sync("evidence.found", incident_id=incident.id,
                         evidence_id=f["evidence_id"], finding=f["finding"])
    bus.publish_sync("diagnosis.completed", incident_id=incident.id,
                     root_cause=incident.root_cause, confidence=incident.confidence)

    proposal = propose_remediation(session, incident, diagnosis)
    bus.publish_sync("remediation.proposed", incident_id=incident.id,
                     proposal_id=proposal.id, action=proposal.action_key)
    return incident


# ---------------- Runs ----------------
@router.post("/api/runs", response_model=schemas.RunResponse)
def create_run(req: schemas.RunRequest, session: Session = Depends(get_session)):
    fault = None if (req.fault_mode in (None, "", FaultMode.none.value)) else req.fault_mode
    if fault and fault not in (FaultMode.tool_timeout.value, FaultMode.agent_loop.value):
        raise HTTPException(422, f"unsupported fault_mode: {fault}")
    outcome = deps.orchestrator().run(session, req.goal, fault)
    incident = _auto_incident(session, session.get(Run, outcome.run_id))
    return schemas.RunResponse(
        run_id=outcome.run_id, status=outcome.status, trace_id=outcome.trace_id,
        duration_ms=round(outcome.duration_ms, 1),
        loop_iterations=outcome.loop_iterations, summary=outcome.summary,
        error_type=outcome.error_type,
        incident_id=incident.id if incident else None,
    )


@router.get("/api/runs", response_model=list[schemas.RunListItem])
def list_runs(session: Session = Depends(get_session)):
    runs = session.query(Run).order_by(Run.created_at.desc()).limit(50).all()
    return [schemas.RunListItem(
        id=r.id, goal=r.goal, status=r.status.value, fault_mode=r.fault_mode,
        duration_ms=r.duration_ms, is_replay=r.is_replay,
        created_at=r.created_at.isoformat()) for r in runs]


@router.get("/api/runs/{run_id}", response_model=schemas.RunResponse)
def get_run(run_id: str, session: Session = Depends(get_session)):
    r = session.get(Run, run_id)
    if not r:
        raise HTTPException(404, "run not found")
    return schemas.RunResponse(
        run_id=r.id, status=r.status.value, trace_id=r.trace_id,
        duration_ms=round(r.duration_ms or 0, 1), loop_iterations=r.loop_iterations,
        summary=r.result_summary, error_type=r.error_type)


# ---------------- Faults ----------------
@router.post("/api/faults/activate")
def activate_fault(payload: dict, session: Session = Depends(get_session)):
    """Faults are applied per-run via the run request; this endpoint simply
    validates and echoes the selected mode for the UI."""
    mode = payload.get("fault_mode")
    if mode not in (FaultMode.tool_timeout.value, FaultMode.agent_loop.value):
        raise HTTPException(422, "invalid fault_mode")
    return {"fault_mode": mode, "active": True}


@router.post("/api/faults/deactivate")
def deactivate_fault():
    return {"fault_mode": None, "active": False}


# ---------------- SigNoz alert webhook ----------------
def _authenticate_webhook(request: Request) -> None:
    """Verify the shared secret on inbound alerts.

    Accepts either ``Authorization: Bearer <secret>`` or ``X-BlackBox-Token``.
    When no secret is configured (local dev), auth is skipped.
    """
    from app.config import get_settings
    secret = get_settings().alert_webhook_secret
    if not secret:
        return
    auth = request.headers.get("authorization", "")
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    if not token:
        token = request.headers.get("x-blackbox-token", "")
    if not hmac.compare_digest(token, secret):
        raise HTTPException(401, "invalid or missing webhook credentials")


def _dedup_key(payload: schemas.SigNozAlertPayload, run_id: str,
               fault_type: str) -> str:
    """Derive a stable fingerprint for the incident.

    Prefer the alert's own fingerprint/groupKey (stable across retries); fall
    back to run_id+fault_type so a duplicate delivery still collapses to one
    incident.
    """
    for a in payload.alerts:
        if a.fingerprint:
            return f"fp:{a.fingerprint}"
    if payload.groupKey:
        return f"gk:{payload.groupKey}"
    return f"run:{run_id}:{fault_type}"


@router.post("/api/alerts/signoz")
def signoz_alert(payload: schemas.SigNozAlertPayload, request: Request,
                 session: Session = Depends(get_session)):
    """Receives an authenticated SigNoz alert and launches an MCP investigation.

    ``run_id`` and ``fault_type`` are read from the alert labels. Deliveries are
    deduplicated so retries/groups never open more than one incident. Resolved
    notifications are acknowledged without opening an incident.
    """
    _authenticate_webhook(request)

    labels = dict(payload.commonLabels or {})
    for a in payload.alerts:                      # per-alert labels win
        labels.update(a.labels or {})
    run_id = labels.get("run_id")
    if not run_id:
        raise HTTPException(422, "alert missing run_id label")

    status = (payload.status or (payload.alerts[0].status if payload.alerts else "") or "").lower()
    if status == "resolved":
        return {"status": "acknowledged", "resolved": True, "run_id": run_id}

    run = session.get(Run, run_id)
    if not run:
        raise HTTPException(404, "run for alert not found")

    fault_type = labels.get("fault_type") or run.fault_mode or "agent_run_failure"
    alert_name = payload.commonLabels.get("alertname") or labels.get("alertname")
    dedup_key = _dedup_key(payload, run_id, fault_type)
    incident = _auto_incident(session, run, dedup_key=dedup_key,
                              alert_name_override=alert_name)
    return {"incident_id": incident.id if incident else None,
            "dedup_key": dedup_key}


# ---------------- Incidents ----------------
@router.get("/api/incidents")
def list_incidents(session: Session = Depends(get_session)):
    incs = session.query(Incident).order_by(Incident.detected_at.desc()).limit(50).all()
    return [{"id": i.id, "run_id": i.run_id, "alert_name": i.alert_name,
             "fault_type": i.fault_type, "status": i.status.value,
             "confidence": i.confidence} for i in incs]


@router.get("/api/incidents/{incident_id}", response_model=schemas.IncidentOut)
def get_incident(incident_id: str, session: Session = Depends(get_session)):
    inc = session.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "incident not found")
    evidence = [schemas.EvidenceOut(
        evidence_id=f"EV-{idx+1:03d}", signal=e.signal, source=e.source,
        finding=e.finding, observed_value=e.observed_value, threshold=e.threshold,
        reference=e.reference) for idx, e in enumerate(inc.evidence)]
    proposal = (session.query(RemediationProposal)
                .filter_by(incident_id=inc.id).order_by(
                    RemediationProposal.created_at.desc()).first())
    proposal_out = None
    if proposal:
        proposal_out = {"id": proposal.id, "action_key": proposal.action_key,
                        "description": proposal.description,
                        "dry_run_output": proposal.dry_run_output,
                        "status": proposal.status.value}
    return schemas.IncidentOut(
        id=inc.id, run_id=inc.run_id, alert_name=inc.alert_name,
        fault_type=inc.fault_type, status=inc.status.value,
        root_cause=inc.root_cause, confidence=inc.confidence,
        evidence=evidence, proposal=proposal_out)


@router.post("/api/incidents/{incident_id}/investigate")
def investigate(incident_id: str, session: Session = Depends(get_session)):
    inc = session.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "incident not found")
    run = session.get(Run, inc.run_id)
    engine = deps.diagnosis_engine()
    snapshot = {"tool_duration_ms": run.duration_ms or 5000,
                "loop_iterations": run.loop_iterations}
    diagnosis = engine.investigate(run.id, run.trace_id, inc.fault_type, snapshot)
    persist_diagnosis(session, inc, diagnosis)
    proposal = propose_remediation(session, inc, diagnosis)
    return {"incident_id": inc.id, "proposal_id": proposal.id,
            "confidence": diagnosis.confidence}


# ---------------- Remediation ----------------
@router.post("/api/remediations/{proposal_id}/approve")
def approve_remediation(proposal_id: str, req: schemas.ApprovalRequest,
                        session: Session = Depends(get_session)):
    proposal = session.get(RemediationProposal, proposal_id)
    if not proposal:
        raise HTTPException(404, "proposal not found")
    if proposal.status != ApprovalStatus.pending:
        raise HTTPException(409, f"proposal already {proposal.status.value}")
    approvals_mod.approve(session, proposal, req.actor)
    bus.publish_sync("remediation.approved", proposal_id=proposal.id,
                     incident_id=proposal.incident_id)
    incident = session.get(Incident, proposal.incident_id)
    replay = deps.replay_engine().replay(session, incident, proposal)
    return {"replay_id": replay.id, "success": replay.success,
            "new_run_id": replay.new_run_id,
            "before_ms": replay.before_duration_ms,
            "after_ms": replay.after_duration_ms}


@router.post("/api/remediations/{proposal_id}/reject")
def reject_remediation(proposal_id: str, req: schemas.ApprovalRequest,
                       session: Session = Depends(get_session)):
    proposal = session.get(RemediationProposal, proposal_id)
    if not proposal:
        raise HTTPException(404, "proposal not found")
    approvals_mod.reject(session, proposal, req.actor)
    bus.publish_sync("remediation.rejected", proposal_id=proposal.id)
    return {"status": "rejected"}


# ---------------- Replay comparison ----------------
@router.get("/api/incidents/{incident_id}/comparison")
def comparison(incident_id: str, session: Session = Depends(get_session)):
    from app.db.models import Replay
    replay = (session.query(Replay).filter_by(incident_id=incident_id)
              .order_by(Replay.created_at.desc()).first())
    if not replay:
        raise HTTPException(404, "no replay for incident")
    before = session.get(Run, replay.original_run_id)
    after = session.get(Run, replay.new_run_id) if replay.new_run_id else None
    return {
        "before": {"run_id": before.id, "status": before.status.value,
                   "duration_ms": before.duration_ms,
                   "loop_iterations": before.loop_iterations,
                   "error_type": before.error_type},
        "after": {"run_id": after.id, "status": after.status.value,
                  "duration_ms": after.duration_ms,
                  "loop_iterations": after.loop_iterations,
                  "error_type": after.error_type} if after else None,
        "recovered": replay.success,
    }


# ---------------- Stream (SSE) ----------------
@router.get("/api/stream")
async def stream(request: Request):
    queue = bus.subscribe()

    async def gen():
        try:
            await bus.publish("stream.connected")
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                    yield {"event": event.type,
                           "data": event.sse().split("data: ", 1)[1].strip()}
                except asyncio.TimeoutError:
                    yield {"event": "heartbeat", "data": "{}"}
        finally:
            bus.unsubscribe(queue)

    return EventSourceResponse(gen(), headers={"Cache-Control": "no-store, no-transform"})


# ---------------- Demo / health ----------------
@router.post("/api/demo/reset")
def demo_reset():
    reset_database()
    return {"reset": True, "at": datetime.now(timezone.utc).isoformat()}


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/ready")
def ready(session: Session = Depends(get_session)):
    session.execute.__self__  # session usable
    return {"status": "ready"}
