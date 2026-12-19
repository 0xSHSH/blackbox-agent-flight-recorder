"""Integration tests for the authenticated, deduplicating SigNoz alert webhook."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app

client = TestClient(app)


def _failed_run() -> str:
    r = client.post("/api/runs", json={"goal": "what is signoz",
                                        "fault_mode": "tool_timeout"})
    assert r.status_code == 200
    return r.json()["run_id"]


def _payload(run_id: str, fingerprint: str = "fp-123", status: str = "firing") -> dict:
    return {
        "status": status,
        "groupKey": "{}:{alertname=\"Tool Timeout Alert\"}",
        "commonLabels": {"alertname": "Tool Timeout Alert", "run_id": run_id,
                         "fault_type": "tool_timeout"},
        "alerts": [{"status": status, "fingerprint": fingerprint,
                    "labels": {"run_id": run_id, "fault_type": "tool_timeout"}}],
    }


def test_webhook_dedup_creates_single_incident():
    run_id = _failed_run()
    p = _payload(run_id)

    r1 = client.post("/api/alerts/signoz", json=p)
    r2 = client.post("/api/alerts/signoz", json=p)          # identical retry
    assert r1.status_code == 200 and r2.status_code == 200
    inc1 = r1.json()["incident_id"]
    inc2 = r2.json()["incident_id"]
    assert inc1 and inc1 == inc2, "duplicate alert must not open a second incident"


def test_webhook_resolved_is_acknowledged_not_opened():
    run_id = _failed_run()
    r = client.post("/api/alerts/signoz", json=_payload(run_id, status="resolved"))
    assert r.status_code == 200
    assert r.json().get("resolved") is True
    assert "incident_id" not in r.json()


def test_webhook_requires_run_id():
    p = _payload("nonexistent")
    p["commonLabels"].pop("run_id")
    p["alerts"][0]["labels"].pop("run_id")
    r = client.post("/api/alerts/signoz", json=p)
    assert r.status_code == 422


def test_webhook_authentication(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "alert_webhook_secret", "topsecret", raising=False)
    run_id = _failed_run()
    p = _payload(run_id, fingerprint="fp-auth")

    # No credentials -> 401
    assert client.post("/api/alerts/signoz", json=p).status_code == 401
    # Wrong token -> 401
    assert client.post("/api/alerts/signoz", json=p,
                       headers={"Authorization": "Bearer nope"}).status_code == 401
    # Correct bearer token -> 200
    ok = client.post("/api/alerts/signoz", json=p,
                     headers={"Authorization": "Bearer topsecret"})
    assert ok.status_code == 200
    assert ok.json()["incident_id"]
