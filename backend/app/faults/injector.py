"""Deterministic fault injection. No randomness: the same fault_mode always
produces the same failure so the demo is repeatable.

Faults are activated per-run via the API (X-BlackBox-Fault header or request
body), never globally, so healthy runs are unaffected.
"""
from __future__ import annotations

import enum
import time

from opentelemetry import trace

from app.config import get_settings


class FaultMode(str, enum.Enum):
    none = "none"
    tool_timeout = "tool_timeout"
    agent_loop = "agent_loop"


class LoopDetectedError(RuntimeError):
    """Raised when the planner exceeds its safe iteration budget."""


def maybe_inject_tool_timeout(fault_mode: str | None, tool_name: str) -> None:
    """If the tool-timeout fault is active, sleep past the budget and raise.

    The delay is fixed (deterministic). The span is annotated with an event so
    the timeout is visible in SigNoz trace details.
    """
    if fault_mode != FaultMode.tool_timeout.value:
        return
    settings = get_settings()
    budget_ms = settings.tool_timeout_ms
    injected_ms = budget_ms + 3000  # deterministic 3s past the budget
    span = trace.get_current_span()
    span.add_event(
        "fault.injected",
        {"blackbox.fault_mode": FaultMode.tool_timeout.value,
         "blackbox.tool.name": tool_name,
         "blackbox.injected_delay_ms": injected_ms},
    )
    # Sleep a short real amount to make the latency visible without stalling the
    # demo, then raise the deterministic timeout.
    time.sleep(min(injected_ms, 3000) / 1000)
    raise TimeoutError(
        f"tool '{tool_name}' exceeded {budget_ms}ms budget (took ~{injected_ms}ms)"
    )


def loop_budget(fault_mode: str | None, configured_max: int) -> int:
    """Return the iteration budget. Under the agent-loop fault the planner is
    forced to keep requesting the same action, so we allow it to run until the
    detector trips at `configured_max + 2`."""
    if fault_mode == FaultMode.agent_loop.value:
        return configured_max + 4  # detector will trip before this hard stop
    return configured_max
