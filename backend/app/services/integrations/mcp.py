"""Minimal MCP (Model Context Protocol) client.

Speaks JSON-RPC 2.0 over the MCP streamable-HTTP transport: `initialize`,
`tools/list` and `tools/call`. Servers are configured with MCP_SERVERS as a JSON
array of {"name", "url", "token"?}. This is a real client, not a mock: if no
servers are configured the registry reports that clearly and the direct REST
adapters remain the fallback path.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from ...config import Settings, settings as default_settings

logger = logging.getLogger("pm_agent.mcp")


class MCPError(RuntimeError):
    pass


class MCPClient:
    def __init__(self, name: str, url: str, token: str | None = None) -> None:
        self.name = name
        self.url = url
        self.token = token
        self._request_id = 0

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _post(self, method: str, params: dict | None = None) -> dict:
        self._request_id += 1
        payload = {"jsonrpc": "2.0", "id": self._request_id, "method": method, "params": params or {}}
        with httpx.Client(timeout=25) as client:
            response = client.post(self.url, json=payload, headers=self._headers())
        if response.status_code >= 400:
            raise MCPError(f"MCP server {self.name} returned {response.status_code}")
        body = response.text.strip()
        if body.startswith("event:") or body.startswith("data:"):
            data_lines = [line[5:].strip() for line in body.splitlines() if line.startswith("data:")]
            body = data_lines[-1] if data_lines else ""
        try:
            message = json.loads(body)
        except json.JSONDecodeError as exc:
            raise MCPError(f"MCP server {self.name} returned a non-JSON response") from exc
        if "error" in message:
            raise MCPError(f"MCP error from {self.name}: {message['error'].get('message')}")
        return message.get("result", {})

    def initialize(self) -> dict:
        return self._post(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "ai-project-manager-agent", "version": "1.0.0"},
            },
        )

    def list_tools(self) -> list[dict]:
        return self._post("tools/list").get("tools", [])

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        return self._post("tools/call", {"name": name, "arguments": arguments or {}})


class MCPRegistry:
    """Configured MCP servers and their tools."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or default_settings
        self.servers = [
            MCPClient(entry.get("name", f"server-{i}"), entry["url"], entry.get("token"))
            for i, entry in enumerate(self.settings.mcp_servers or [])
            if entry.get("url")
        ]

    @property
    def configured(self) -> bool:
        return bool(self.servers)

    def health(self) -> list[dict]:
        results: list[dict] = []
        for server in self.servers:
            try:
                info = server.initialize()
                tools = server.list_tools()
                results.append(
                    {
                        "name": server.name,
                        "url": server.url,
                        "status": "connected",
                        "server": info.get("serverInfo", {}),
                        "tools": [tool.get("name") for tool in tools],
                    }
                )
            except Exception as exc:  # noqa: BLE001 - reported to the admin UI
                results.append(
                    {"name": server.name, "url": server.url, "status": "error", "error": str(exc), "tools": []}
                )
        return results

    def find_tool(self, *keywords: str) -> tuple[MCPClient, str] | None:
        for server in self.servers:
            try:
                for tool in server.list_tools():
                    name = tool.get("name", "").lower()
                    if any(keyword.lower() in name for keyword in keywords):
                        return server, tool.get("name")
            except Exception:  # noqa: BLE001
                continue
        return None

    def call(self, tool_name: str, arguments: dict[str, Any]) -> Any:
        for server in self.servers:
            try:
                names = {tool.get("name") for tool in server.list_tools()}
            except Exception:  # noqa: BLE001
                continue
            if tool_name in names:
                return server.call_tool(tool_name, arguments)
        raise MCPError(f"No configured MCP server exposes a tool named '{tool_name}'")
