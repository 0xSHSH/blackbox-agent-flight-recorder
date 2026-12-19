#!/usr/bin/env python3
"""Real alert-webhook test — run against the live BlackBox API.

Proves the authenticated, deduplicating webhook end to end:
  1. create a failing run (so an incident target exists)
  2. POST a firing alert with no/invalid auth  -> 401 (when a secret is set)
  3. POST a firing alert with valid auth        -> 200 + incident_id
  4. POST the SAME alert again                   -> 200 + SAME incident_id (dedup)
  5. POST a resolved alert                        -> 200 + acknowledged

Env:
  BLACKBOX_API_URL      default http://localhost:8000
  ALERT_WEBHOOK_SECRET  shared secret configured on the backend (optional)

Usage (from backend/, venv active, backend running):
    ALERT_WEBHOOK_SECRET=<secret> python scripts/test_alert_webhook.py
"""
from __future__ import annotations

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import os
import sys

import httpx

API = os.environ.get("BLACKBOX_API_URL", "http://localhost:8000").rstrip("/")
SECRET = os.environ.get("ALERT_WEBHOOK_SECRET", "")


def _alert(run_id: str, fingerprint: str, status: str = "firing") -> dict:
    return {
        "status": status,
        "groupKey": '{}:{alertname="Tool Timeout Alert"}',
        "commonLabels": {"alertname": "Tool Timeout Alert", "run_id": run_id,
                         "fault_type": "tool_timeout"},
        "alerts": [{"status": status, "fingerprint": fingerprint,
                    "labels": {"run_id": run_id, "fault_type": "tool_timeout"}}],
    }


def main() -> int:
    with httpx.Client(timeout=30) as c:
        run = c.post(f"{API}/api/runs",
                     json={"goal": "what is signoz", "fault_mode": "tool_timeout"})
        run.raise_for_status()
        run_id = run.json()["run_id"]
        print(f"OK  : created failing run {run_id}")

        payload = _alert(run_id, "fp-webhook-test")
        hdr = {"Authorization": f"Bearer {SECRET}"} if SECRET else {}

        if SECRET:
            unauth = c.post(f"{API}/api/alerts/signoz", json=payload)
            if unauth.status_code != 401:
                print(f"FAIL: unauthenticated call returned {unauth.status_code}, expected 401")
                return 1
            print("OK  : unauthenticated webhook rejected (401)")

        r1 = c.post(f"{API}/api/alerts/signoz", json=payload, headers=hdr)
        r1.raise_for_status()
        inc1 = r1.json().get("incident_id")
        if not inc1:
            print(f"FAIL: first alert did not create an incident: {r1.json()}")
            return 1
        print(f"OK  : firing alert created incident {inc1}")

        r2 = c.post(f"{API}/api/alerts/signoz", json=payload, headers=hdr)
        r2.raise_for_status()
        inc2 = r2.json().get("incident_id")
        if inc2 != inc1:
            print(f"FAIL: duplicate alert opened a different incident ({inc2} != {inc1})")
            return 1
        print(f"OK  : duplicate alert deduplicated to the same incident {inc2}")

        resolved = c.post(f"{API}/api/alerts/signoz",
                          json=_alert(run_id, "fp-webhook-test", status="resolved"),
                          headers=hdr)
        resolved.raise_for_status()
        if not resolved.json().get("resolved"):
            print(f"FAIL: resolved alert not acknowledged: {resolved.json()}")
            return 1
        print("OK  : resolved alert acknowledged (no new incident)")

    print("\nALERT WEBHOOK TEST: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
