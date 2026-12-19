#!/usr/bin/env python3
"""Real MCP connection test — run on the host with SigNoz + MCP up.

Proves the SigNoz MCP server is reachable and speaks MCP:
  1. GET  {MCP_LIVEZ_URL}                 -> 200
  2. MCP  initialize + notifications/initialized
  3. MCP  tools/list                      -> the official signoz_* tools present

Usage (from backend/, venv active):
    SIGNOZ_API_KEY=<key> python scripts/verify_mcp.py

Exits non-zero on failure so CI / the demo runner can gate on it.
"""
from __future__ import annotations

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sys

import httpx

from app.config import get_settings
from app.investigation.signoz_mcp_transport import SigNozMCPTransport

# Tools the BlackBox investigation depends on (must exist on the server).
REQUIRED_TOOLS = {
    "signoz_search_traces", "signoz_get_trace_details",
    "signoz_query_metrics", "signoz_search_logs",
}


def main() -> int:
    s = get_settings()
    print(f"MCP endpoint : {s.mcp_endpoint}")
    print(f"MCP livez    : {s.mcp_livez_url}")

    # 1. Liveness
    try:
        r = httpx.get(s.mcp_livez_url, timeout=5)
    except httpx.HTTPError as exc:
        print(f"FAIL: /livez unreachable: {exc}")
        return 1
    if r.status_code != 200:
        print(f"FAIL: /livez returned HTTP {r.status_code}")
        return 1
    print("OK  : /livez -> 200")

    # 2 + 3. Handshake + tool discovery
    if not s.signoz_api_key:
        print("WARN: SIGNOZ_API_KEY is empty — server may reject authenticated calls")
    try:
        with SigNozMCPTransport(s.mcp_endpoint, s.signoz_api_key,
                                timeout=s.mcp_timeout_seconds) as mcp:
            tools = mcp.list_tools()
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: MCP handshake/tools-list failed: {exc}")
        return 1

    names = {t.get("name") for t in tools}
    print(f"OK  : MCP initialized; {len(names)} tools advertised")
    missing = REQUIRED_TOOLS - names
    if missing:
        print(f"FAIL: required tools missing from server: {sorted(missing)}")
        return 1
    print(f"OK  : all required tools present: {sorted(REQUIRED_TOOLS)}")
    print("\nMCP CONNECTION TEST: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
