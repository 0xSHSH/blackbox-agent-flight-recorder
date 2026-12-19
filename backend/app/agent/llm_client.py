"""LLM client with a single provider (OpenAI) and a deterministic offline
fallback. The fallback guarantees the demo works with no network / no key.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from opentelemetry.trace import Status, StatusCode

from app.config import get_settings
from app.telemetry import conventions as conv
from app.telemetry.metrics import get_metrics
from app.telemetry.otel_setup import get_tracer
from app.telemetry.redaction import redact


@dataclass
class LLMResult:
    text: str
    input_tokens: int
    output_tokens: int
    model: str
    offline: bool


class LLMClient:
    def __init__(self) -> None:
        self._settings = get_settings()

    def generate(self, prompt: str, run_id: str, operation: str = "chat") -> LLMResult:
        tracer = get_tracer("blackbox.llm")
        metrics = get_metrics()
        settings = self._settings

        with tracer.start_as_current_span("blackbox.llm.generate") as span:
            for k, v in conv.genai_llm_attributes(
                model=settings.llm_model, operation=operation,
                provider=settings.llm_provider, conversation_id=run_id,
            ).items():
                span.set_attribute(k, v)
            span.set_attribute(conv.BB_RUN_ID, run_id)
            # Prompt itself is redacted; only a marker is attached.
            span.set_attribute("blackbox.prompt_marker", redact(prompt))

            try:
                if settings.use_offline_llm:
                    result = self._offline_generate(prompt)
                else:
                    result = self._openai_generate(prompt)

                span.set_attribute(conv.GEN_AI_USAGE_INPUT_TOKENS, result.input_tokens)
                span.set_attribute(conv.GEN_AI_USAGE_OUTPUT_TOKENS, result.output_tokens)
                span.set_attribute("blackbox.llm.offline", result.offline)
                metrics.llm_input_tokens.add(result.input_tokens, {"model": result.model})
                metrics.llm_output_tokens.add(result.output_tokens, {"model": result.model})
                span.set_status(Status(StatusCode.OK))
                return result
            except Exception as exc:  # noqa: BLE001 - fall back deterministically
                span.record_exception(exc)
                span.add_event("llm.fallback", {"reason": type(exc).__name__})
                result = self._offline_generate(prompt)
                span.set_attribute("blackbox.llm.offline", True)
                span.set_status(Status(StatusCode.OK))
                return result

    def _offline_generate(self, prompt: str) -> LLMResult:
        """Deterministic template-based synthesis over retrieved context."""
        time.sleep(0.05)
        # Extract the appended context block if present.
        summary = prompt.strip().split("\n")[-1][:400]
        text = (
            "Based on the retrieved sources, here is a concise, grounded answer. "
            + summary
        )
        return LLMResult(
            text=text,
            input_tokens=max(8, len(prompt) // 4),
            output_tokens=max(8, len(text) // 4),
            model=self._settings.llm_model,
            offline=True,
        )

    def _openai_generate(self, prompt: str) -> LLMResult:
        from openai import OpenAI  # imported lazily so offline mode has no dep

        client = OpenAI(api_key=self._settings.openai_api_key,
                        timeout=self._settings.llm_timeout_seconds)
        resp = client.chat.completions.create(
            model=self._settings.llm_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        usage = resp.usage
        return LLMResult(
            text=resp.choices[0].message.content or "",
            input_tokens=getattr(usage, "prompt_tokens", 0),
            output_tokens=getattr(usage, "completion_tokens", 0),
            model=self._settings.llm_model,
            offline=False,
        )
