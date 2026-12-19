"""Agent run orchestrator: owns the run lifecycle, the root span, loop
detection, persistence and event emission.

Workflow: plan -> retrieve -> (loop guard) -> synthesize -> validate -> persist.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode
from sqlalchemy.orm import Session

from app.agent.llm_client import LLMClient
from app.agent.planner import Planner
from app.agent.retriever import Retriever
from app.agent.tools.summarize import format_citations
from app.config import get_settings
from app.db.models import Run, RunStatus
from app.events import bus
from app.faults.injector import (FaultMode, LoopDetectedError, loop_budget)
from app.telemetry import conventions as conv
from app.telemetry.metrics import get_metrics
from app.telemetry.otel_setup import get_tracer


@dataclass
class RunOutcome:
    run_id: str
    status: str
    trace_id: str | None
    duration_ms: float
    loop_iterations: int
    summary: str | None
    error_type: str | None


class AgentOrchestrator:
    def __init__(self) -> None:
        self._planner = Planner()
        self._retriever = Retriever()
        self._llm = LLMClient()

    def run(self, session: Session, goal: str, fault_mode: str | None,
            max_iterations: int | None = None, is_replay: bool = False) -> RunOutcome:
        settings = get_settings()
        metrics = get_metrics()
        tracer = get_tracer("blackbox.agent")
        max_iter = max_iterations or settings.default_max_iterations

        run = Run(
            goal=goal, fault_mode=fault_mode, status=RunStatus.running,
            is_replay=is_replay,
            config_snapshot={"max_iterations": max_iter,
                             "fault_mode": fault_mode or FaultMode.none.value},
        )
        session.add(run)
        session.commit()
        session.refresh(run)

        metrics.agent_runs.add(1, {"replay": str(is_replay).lower()})
        bus.publish_sync("run.started", run_id=run.id, goal=goal,
                         fault_mode=fault_mode, is_replay=is_replay)

        start = time.perf_counter()
        error_type: str | None = None
        summary: str | None = None
        iterations = 0
        status = RunStatus.failure
        trace_id = None

        with tracer.start_as_current_span("blackbox.agent.run") as root:
            trace_id = format(root.get_span_context().trace_id, "032x")
            root.set_attribute(conv.BB_RUN_ID, run.id)
            root.set_attribute(conv.BB_FAULT_MODE, fault_mode or FaultMode.none.value)
            root.set_attribute("blackbox.is_replay", is_replay)
            budget = loop_budget(fault_mode, max_iter)

            try:
                docs: list[dict] = []
                while iterations < budget:
                    bus.publish_sync("agent.step.started", run_id=run.id,
                                     iteration=iterations)
                    step = self._planner.plan(goal, iterations, fault_mode, run.id)

                    if step.action == "search":
                        bus.publish_sync("tool.started", run_id=run.id,
                                         tool="knowledge_search")
                        docs = self._retriever.search(step.query, fault_mode, run.id)
                        iterations += 1
                        # Loop detection: too many search iterations = loop.
                        if fault_mode == FaultMode.agent_loop.value and iterations > max_iter:
                            root.add_event("loop.detected",
                                           {"iterations": iterations, "limit": max_iter})
                            bus.publish_sync("loop.detected", run_id=run.id,
                                             iterations=iterations, limit=max_iter)
                            raise LoopDetectedError(
                                f"planner exceeded {max_iter} iterations ({iterations})")
                        continue

                    if step.action == "synthesize":
                        citations = format_citations(docs, run.id)
                        context = " ".join(d["text"] for d in docs)
                        prompt = f"Answer the question using only this context.\nQuestion: {goal}\nContext: {context}"
                        with tracer.start_as_current_span("blackbox.response.validate") as vspan:
                            llm = self._llm.generate(prompt, run.id)
                            summary = llm.text + " " + " ".join(citations)
                            valid = bool(summary and len(summary) > 20)
                            vspan.set_attribute("blackbox.response.valid", valid)
                            if not valid:
                                raise ValueError("invalid structured output")
                        status = RunStatus.success
                        break
                else:
                    raise LoopDetectedError("iteration budget exhausted")

                root.set_status(Status(StatusCode.OK))

            except (TimeoutError, LoopDetectedError, ValueError) as exc:
                error_type = type(exc).__name__
                status = RunStatus.failure
                metrics.agent_failures.add(1, {"error": error_type,
                                                "fault_mode": fault_mode or "none"})
                root.record_exception(exc)
                root.set_status(Status(StatusCode.ERROR, str(exc)))
                bus.publish_sync("run.failed", run_id=run.id, error_type=error_type,
                                 message=str(exc))

        duration_ms = (time.perf_counter() - start) * 1000
        metrics.agent_duration.record(duration_ms, {"status": status.value})
        metrics.loop_iterations.record(iterations, {"fault_mode": fault_mode or "none"})

        run.status = status
        run.trace_id = trace_id
        run.duration_ms = duration_ms
        run.loop_iterations = iterations
        run.result_summary = summary
        run.error_type = error_type
        session.commit()

        if status == RunStatus.success:
            bus.publish_sync("run.completed", run_id=run.id,
                             duration_ms=round(duration_ms, 1))

        return RunOutcome(run_id=run.id, status=status.value, trace_id=trace_id,
                          duration_ms=duration_ms, loop_iterations=iterations,
                          summary=summary, error_type=error_type)
