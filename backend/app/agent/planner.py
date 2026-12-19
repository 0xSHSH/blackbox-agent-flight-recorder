"""The planner decides the next action. Under the agent-loop fault it is forced
to repeatedly choose the same 'search' action, which the loop detector catches.
"""
from __future__ import annotations

from dataclasses import dataclass

from opentelemetry import trace

from app.faults.injector import FaultMode
from app.telemetry import conventions as conv
from app.telemetry.otel_setup import get_tracer


@dataclass
class PlanStep:
    action: str  # "search" | "synthesize"
    query: str


class Planner:
    def plan(self, goal: str, iteration: int, fault_mode: str | None,
             run_id: str) -> PlanStep:
        tracer = get_tracer("blackbox.agent")
        with tracer.start_as_current_span("blackbox.agent.plan") as span:
            span.set_attribute(conv.BB_RUN_ID, run_id)
            span.set_attribute(conv.BB_LOOP_ITERATION, iteration)

            if fault_mode == FaultMode.agent_loop.value:
                # Broken planner: never advances to synthesis.
                span.add_event("plan.decision", {"action": "search", "looping": True})
                return PlanStep(action="search", query=goal)

            # Healthy planner: search once, then synthesize.
            if iteration == 0:
                span.add_event("plan.decision", {"action": "search"})
                return PlanStep(action="search", query=goal)
            span.add_event("plan.decision", {"action": "synthesize"})
            return PlanStep(action="synthesize", query=goal)
