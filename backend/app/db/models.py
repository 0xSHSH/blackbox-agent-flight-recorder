"""SQLAlchemy ORM models. SQLite is used for the MVP: zero-config, file-based,
perfectly adequate for a local, single-node demo.

No prompts, documents, API keys or sensitive responses are stored.
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (JSON, DateTime, Enum, Float, ForeignKey, Integer,
                        String, Text)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _uid(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class RunStatus(str, enum.Enum):
    running = "running"
    success = "success"
    failure = "failure"


class IncidentStatus(str, enum.Enum):
    open = "open"
    investigating = "investigating"
    diagnosed = "diagnosed"
    awaiting_approval = "awaiting_approval"
    remediating = "remediating"
    replaying = "replaying"
    resolved = "resolved"
    rejected = "rejected"


class ApprovalStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: _uid("run"))
    goal: Mapped[str] = mapped_column(Text)
    fault_mode: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[RunStatus] = mapped_column(Enum(RunStatus), default=RunStatus.running)
    trace_id: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    loop_iterations: Mapped[int] = mapped_column(Integer, default=0)
    config_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    result_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_type: Mapped[str | None] = mapped_column(String, nullable=True)
    is_replay: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    incidents: Mapped[list["Incident"]] = relationship(back_populates="run")


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: _uid("inc"))
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    alert_name: Mapped[str] = mapped_column(String)
    fault_type: Mapped[str] = mapped_column(String)
    # Stable fingerprint used to deduplicate repeated alert deliveries for the
    # same underlying incident (SigNoz Alertmanager retries + groups). Unique so
    # a duplicate webhook can never open a second incident.
    dedup_key: Mapped[str | None] = mapped_column(String, unique=True, index=True, nullable=True)
    status: Mapped[IncidentStatus] = mapped_column(
        Enum(IncidentStatus), default=IncidentStatus.open
    )
    root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    diagnosed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    run: Mapped[Run] = relationship(back_populates="incidents")
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="incident")
    proposals: Mapped[list["RemediationProposal"]] = relationship(back_populates="incident")


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: _uid("ev"))
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    signal: Mapped[str] = mapped_column(String)  # trace | metric | log
    source: Mapped[str] = mapped_column(String)  # signoz_mcp | local_snapshot
    finding: Mapped[str] = mapped_column(Text)
    observed_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    reference: Mapped[dict] = mapped_column(JSON, default=dict)  # trace_id, span_id, etc.

    incident: Mapped[Incident] = relationship(back_populates="evidence")


class RemediationProposal(Base):
    __tablename__ = "remediation_proposals"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: _uid("rem"))
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    action_key: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(Text)
    dry_run_output: Mapped[dict] = mapped_column(JSON, default=dict)
    config_patch: Mapped[dict] = mapped_column(JSON, default=dict)
    idempotency_key: Mapped[str] = mapped_column(String, unique=True)
    status: Mapped[ApprovalStatus] = mapped_column(
        Enum(ApprovalStatus), default=ApprovalStatus.pending
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    incident: Mapped[Incident] = relationship(back_populates="proposals")


class Replay(Base):
    __tablename__ = "replays"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: _uid("rpl"))
    original_run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    new_run_id: Mapped[str | None] = mapped_column(ForeignKey("runs.id"), nullable=True)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), index=True)
    success: Mapped[bool] = mapped_column(default=False)
    before_duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    after_duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: _uid("aud"))
    entity_type: Mapped[str] = mapped_column(String)
    entity_id: Mapped[str] = mapped_column(String, index=True)
    action: Mapped[str] = mapped_column(String)
    actor: Mapped[str] = mapped_column(String, default="system")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
