"""Redaction utilities. Prompts, retrieved documents, PII and secrets must
never leave the process as telemetry. We only export lengths and hashes."""
from __future__ import annotations

import hashlib

from app.config import get_settings


def redact(text: str) -> str:
    """Return a non-reversible marker instead of the raw text."""
    if not get_settings().redact_prompts:
        return text
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    return f"<redacted len={len(text)} sha={digest}>"


def safe_len(text: str | None) -> int:
    return len(text) if text else 0
