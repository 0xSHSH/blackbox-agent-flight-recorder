#!/usr/bin/env python3
"""Real telemetry presence test — proves BlackBox spans landed in SigNoz.

Run AFTER generating at least one agent run (so telemetry has been exported).
Queries SigNoz *through the MCP server* (no fabricated API paths):

  1. signoz_list_services       -> the BlackBox service is registered
  2. signoz_search_traces       -> at least one span for the service exists

Usage (from backend/, venv active, SigNoz + MCP up, a run already executed):
    SIGNOZ_API_KEY=<key> python scripts/verify_telemetry.py

Exits non-zero if the telemetry is not present.
"""
from __future__ import annotations

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sys

from app.config import get_settings
from app.investigation.mcp_client import _as_rows
from app.investigation.signoz_mcp_transport import SigNozMCPTransport


def main() -> int:
    s = get_settings()
    service = s.otel_service_name
    print(f"Looking for telemetry from service: {service}")

    try:
        with SigNozMCPTransport(s.mcp_endpoint, s.signoz_api_key,
                                timeout=s.mcp_timeout_seconds) as mcp:
            svc_res = mcp.call_tool("signoz_list_services", {
                "timeRange": "6h",
                "searchContext": "confirm BlackBox service reported telemetry",
            })
            services = _as_rows(SigNozMCPTransport.result_json(svc_res))
            names = {str(r.get("serviceName") or r.get("service") or r.get("name"))
                     for r in services}
            print(f"Services seen by SigNoz: {sorted(n for n in names if n)}")
            if service not in names:
                print(f"FAIL: service '{service}' not found in SigNoz yet")
                return 1
            print(f"OK  : service '{service}' present")

            tr_res = mcp.call_tool("signoz_search_traces", {
                "service": service,
                "timeRange": "6h",
                "limit": 5,
                "searchContext": "confirm at least one BlackBox span exists",
            })
            traces = _as_rows(SigNozMCPTransport.result_json(tr_res))
            if not traces:
                print("FAIL: no traces found for the service in the last 6h")
                return 1
            print(f"OK  : {len(traces)} trace row(s) returned for the service")
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: telemetry query failed: {exc}")
        return 1

    print("\nTELEMETRY PRESENCE TEST: PASS (source = signoz_mcp)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
