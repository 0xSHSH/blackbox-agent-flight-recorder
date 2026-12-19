"""Remediation actions. Exactly two, both idempotent config patches applied
only to the *replay* run (never mutating global state, so blast radius is a
single run)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RemediationAction:
    key: str
    description: str
    # config_patch is merged into the replay run's config; it disables the fault
    # and/or tightens limits.
    config_patch: dict


ACTIONS: dict[str, RemediationAction] = {
    "switch_to_local_fallback": RemediationAction(
        key="switch_to_local_fallback",
        description=("Disable the unhealthy tool path and serve retrieval from the "
                     "deterministic local knowledge base for the replay run."),
        config_patch={"fault_mode": None},
    ),
    "enforce_max_iterations": RemediationAction(
        key="enforce_max_iterations",
        description=("Force the planner into synthesis after the safe iteration "
                     "limit so the loop cannot recur."),
        config_patch={"fault_mode": None, "max_iterations": 2},
    ),
}


def get_action(key: str) -> RemediationAction:
    if key not in ACTIONS:
        raise KeyError(f"unknown remediation action: {key}")
    return ACTIONS[key]
