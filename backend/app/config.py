"""Application configuration loaded from environment variables."""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central, type-safe settings object. Values come from env / .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Application ---
    app_name: str = "blackbox-agent-orchestrator"
    environment: str = "local"
    log_level: str = "INFO"

    # --- LLM ---
    openai_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_provider: str = "openai"
    llm_timeout_seconds: float = 20.0
    # When true (or when no key is present) the deterministic offline LLM is used.
    llm_offline_mode: bool = False

    # --- Database ---
    database_url: str = "sqlite:///./blackbox.db"

    # --- OpenTelemetry ---
    # Foundry's SigNoz bundles an OTel collector: OTLP gRPC on 4317, HTTP on 4318.
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"        # OTLP/gRPC
    otel_exporter_otlp_http_endpoint: str = "http://localhost:4318"   # OTLP/HTTP
    otel_service_name: str = "blackbox-agent-orchestrator"
    otel_export_interval_ms: int = 1000

    # --- SigNoz ---
    # Current Foundry default: the SigNoz UI/apiserver is served on :8080.
    signoz_api_url: str = "http://localhost:8080"
    signoz_api_key: str = ""

    # --- SigNoz MCP ---
    # Real MCP server deployed by Foundry (mcp.spec.enabled). The endpoint is the
    # server URL + /mcp; liveness is exposed on /livez. When MCP/live SigNoz is
    # unavailable the investigation engine falls back to the local telemetry
    # snapshot so it never crashes (fallback evidence is tagged local_snapshot).
    mcp_enabled: bool = True
    mcp_endpoint: str = "http://localhost:8000/mcp"
    mcp_livez_url: str = "http://localhost:8000/livez"
    mcp_timeout_seconds: float = 15.0
    # Relative lookback window handed to time-ranged MCP tools (m/h/d).
    mcp_lookback: str = "1h"

    # --- Demo ---
    demo_mode: bool = True
    default_max_iterations: int = 2
    tool_timeout_ms: int = 2000

    # --- Security ---
    redact_prompts: bool = True
    # Shared secret required on the SigNoz alert webhook. When set, inbound
    # alerts must present it via the Authorization: Bearer <secret> header (or the
    # X-BlackBox-Token header). Empty disables auth (local dev only).
    alert_webhook_secret: str = ""

    @property
    def use_offline_llm(self) -> bool:
        return self.llm_offline_mode or not self.openai_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
