"""Helpers for OpenTelemetry GenAI semantic-convention attributes.

Only attributes defined by the OpenTelemetry GenAI semantic conventions are
emitted under the `gen_ai.*` namespace. BlackBox-specific attributes use the
`blackbox.*` namespace so they are never confused with official conventions.

VERIFY AGAINST CURRENT OFFICIAL DOCUMENTATION:
https://github.com/open-telemetry/semantic-conventions/tree/main/docs/gen-ai
"""
from __future__ import annotations

from typing import Any

# ---- Official OpenTelemetry GenAI attribute keys ----
GEN_AI_SYSTEM = "gen_ai.system"
GEN_AI_OPERATION_NAME = "gen_ai.operation.name"
GEN_AI_REQUEST_MODEL = "gen_ai.request.model"
GEN_AI_USAGE_INPUT_TOKENS = "gen_ai.usage.input_tokens"
GEN_AI_USAGE_OUTPUT_TOKENS = "gen_ai.usage.output_tokens"
GEN_AI_CONVERSATION_ID = "gen_ai.conversation.id"

# ---- BlackBox custom attribute keys (clearly namespaced) ----
BB_RUN_ID = "blackbox.run_id"
BB_INCIDENT_ID = "blackbox.incident_id"
BB_REPLAY_ID = "blackbox.replay_id"
BB_REMEDIATION_ID = "blackbox.remediation_id"
BB_FAULT_MODE = "blackbox.fault_mode"
BB_STEP = "blackbox.step"
BB_LOOP_ITERATION = "blackbox.loop_iteration"
BB_TOOL_NAME = "blackbox.tool.name"
BB_SEARCH_QUERY = "blackbox.search_query"
BB_DOC_COUNT = "blackbox.doc_count"


def genai_llm_attributes(model: str, operation: str, provider: str,
                         conversation_id: str) -> dict[str, Any]:
    """Return standard GenAI attributes for an LLM span."""
    return {
        GEN_AI_SYSTEM: provider,
        GEN_AI_OPERATION_NAME: operation,
        GEN_AI_REQUEST_MODEL: model,
        GEN_AI_CONVERSATION_ID: conversation_id,
    }
