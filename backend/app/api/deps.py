"""Shared singletons for the API layer."""
from __future__ import annotations

from functools import lru_cache

from app.agent.orchestrator import AgentOrchestrator
from app.investigation.diagnosis import DiagnosisEngine
from app.replay.replayer import ReplayEngine


@lru_cache
def orchestrator() -> AgentOrchestrator:
    return AgentOrchestrator()


@lru_cache
def diagnosis_engine() -> DiagnosisEngine:
    return DiagnosisEngine()


@lru_cache
def replay_engine() -> ReplayEngine:
    return ReplayEngine()
