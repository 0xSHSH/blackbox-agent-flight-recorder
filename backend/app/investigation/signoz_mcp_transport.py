"""Minimal, dependency-light client for the SigNoz MCP server.

Speaks the Model Context Protocol over the **Streamable HTTP** transport
(JSON-RPC 2.0), exactly as the official SigNoz MCP server exposes it at
``http://localhost:8000/mcp`` when Foundry deploys it with ``mcp.spec.enabled``.

References (verified against current official docs):
  - Transport / endpoint / auth:  https://signoz.io/docs/ai/signoz-mcp-server/
  - Foundry MCP molding:          https://github.com/SigNoz/foundry/blob/main/docs/concepts/mcp-server.md
  - MCP spec (Streamable HTTP):   https://modelcontextprotocol.io/

Auth model (per-request header, the Foundry compose default): the client sends
a ``SIGNOZ-API-KEY`` header on every request. The deployment holds no secret.

We deliberately avoid the heavyweight ``mcp`` Python SDK so the backend has no
extra runtime dependency: the Streamable HTTP transport is a single POST endpoint
that returns either ``application/json`` or a ``text/event-stream`` (SSE) body,
both of which are trivial to parse.
"""
from __future__ import annotations

import json
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# The MCP protocol revision we negotiate. The server replies with the version it
# actually supports during ``initialize``; we log a mismatch but keep going.
_PROTOCOL_VERSION = "2025-06-18"


class MCPError(RuntimeError):
    """Raised when the MCP server returns a JSON-RPC error or an unexpected body."""


class SigNozMCPTransport:
    """A tiny synchronous MCP Streamable-HTTP client.

    Usage::

        with SigNozMCPTransport(endpoint, api_key) as mcp:
            tools = mcp.list_tools()
            result = mcp.call_tool("signoz_list_services", {"timeRange": "1h"})
    """

    def __init__(self, endpoint: str, api_key: str = "", timeout: float = 15.0) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self._session = httpx.Client(timeout=timeout)
        self._mcp_session_id: str | None = None
        self._rpc_id = 0
        self._initialized = False

    # -- context manager ---------------------------------------------------
    def __enter__(self) -> "SigNozMCPTransport":
        self.initialize()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        # Best-effort session termination (spec: DELETE with the session id).
        if self._mcp_session_id:
            try:
                self._session.delete(self.endpoint, headers=self._headers())
            except httpx.HTTPError:
                pass
        self._session.close()

    # -- low level ---------------------------------------------------------
    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.api_key:
            # Per-request header auth (Foundry compose default).
            headers["SIGNOZ-API-KEY"] = self.api_key
        if self._mcp_session_id:
            headers["Mcp-Session-Id"] = self._mcp_session_id
        if _PROTOCOL_VERSION:
            headers["MCP-Protocol-Version"] = _PROTOCOL_VERSION
        return headers

    def _next_id(self) -> int:
        self._rpc_id += 1
        return self._rpc_id

    @staticmethod
    def _parse_body(resp: "httpx.Response") -> list[dict[str, Any]]:
        """Return the JSON-RPC messages from a JSON or SSE response body."""
        ctype = resp.headers.get("Content-Type", "")
        text = resp.text
        if "text/event-stream" in ctype:
            messages: list[dict[str, Any]] = []
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("data:"):
                    payload = line[len("data:"):].strip()
                    if not payload or payload == "[DONE]":
                        continue
                    try:
                        messages.append(json.loads(payload))
                    except json.JSONDecodeError:
                        continue
            return messages
        if not text.strip():
            return []
        data = json.loads(text)
        return data if isinstance(data, list) else [data]

    def _request(self, method: str, params: dict[str, Any] | None,
                 is_notification: bool = False) -> dict[str, Any] | None:
        body: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        rpc_id: int | None = None
        if not is_notification:
            rpc_id = self._next_id()
            body["id"] = rpc_id

        resp = self._session.post(
            self.endpoint, headers=self._headers(), content=json.dumps(body),
        )
        # Capture / refresh the MCP session id assigned by the server.
        sid = resp.headers.get("Mcp-Session-Id")
        if sid:
            self._mcp_session_id = sid

        if resp.status_code >= 400:
            raise MCPError(f"{method} -> HTTP {resp.status_code}: {resp.text[:300]}")
        if is_notification:
            return None

        for msg in self._parse_body(resp):
            if msg.get("id") == rpc_id:
                if "error" in msg:
                    err = msg["error"]
                    raise MCPError(f"{method} -> JSON-RPC error {err.get('code')}: {err.get('message')}")
                return msg.get("result", {})
        raise MCPError(f"{method} -> no matching JSON-RPC response (id={rpc_id})")

    # -- high level --------------------------------------------------------
    def initialize(self) -> dict[str, Any]:
        result = self._request("initialize", {
            "protocolVersion": _PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "blackbox-flight-recorder", "version": "1.0.0"},
        }) or {}
        server_version = result.get("protocolVersion")
        if server_version and server_version != _PROTOCOL_VERSION:
            logger.info("MCP protocol negotiated: client=%s server=%s",
                        _PROTOCOL_VERSION, server_version)
        # Complete the handshake.
        self._request("notifications/initialized", {}, is_notification=True)
        self._initialized = True
        return result

    def list_tools(self) -> list[dict[str, Any]]:
        if not self._initialized:
            self.initialize()
        result = self._request("tools/list", {}) or {}
        return result.get("tools", [])

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not self._initialized:
            self.initialize()
        return self._request("tools/call", {"name": name, "arguments": arguments}) or {}

    @staticmethod
    def result_text(tool_result: dict[str, Any]) -> str:
        """Concatenate the text blocks from an MCP ``tools/call`` result."""
        parts: list[str] = []
        for block in tool_result.get("content", []) or []:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "\n".join(parts)

    @classmethod
    def result_json(cls, tool_result: dict[str, Any]) -> Any:
        """Return the structured payload from a tool result.

        MCP servers may return a ``structuredContent`` object and/or text blocks
        that contain JSON. We prefer structured content, then fall back to
        parsing the concatenated text as JSON.
        """
        if "structuredContent" in tool_result:
            return tool_result["structuredContent"]
        text = cls.result_text(tool_result)
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text
