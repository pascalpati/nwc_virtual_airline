"""
NWC MCP Client

Synchronous wrapper around the async MCP client SDK.
Connects to the NWC Cargo Tools MCP server over HTTP (streamable-http transport).

Usage:
    from src.mcp.client import MCPToolClient

    client = MCPToolClient("http://localhost:8000/mcp")
    tools  = client.tool_schemas_for_bedrock()   # Bedrock toolConfig list
    result = client.call_tool("query_airports", {"region": "Europe"})
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

log = logging.getLogger(__name__)

DEFAULT_URL = "http://localhost:8000/mcp"


class MCPToolClient:
    """
    Synchronous MCP client for use inside agents.

    Each call opens a fresh HTTP connection to the MCP server —
    stateless by design so agents can be in Lambda or short-lived processes.
    """

    def __init__(self, server_url: str = DEFAULT_URL) -> None:
        self.server_url = server_url

    # ── Public sync API ───────────────────────────────────────────────────────

    def list_tools(self) -> list[dict]:
        """Return list of tool descriptors from the server."""
        return asyncio.run(self._list_tools_async())

    def call_tool(self, name: str, arguments: dict) -> Any:
        """Call a named tool and return the parsed result."""
        return asyncio.run(self._call_tool_async(name, arguments))

    def tool_schemas_for_bedrock(self) -> list[dict]:
        """
        Convert the server's MCP tool list to Bedrock toolConfig format.

        Returns a list ready to pass to Bedrock's ``toolConfig.tools``.
        """
        tools  = self.list_tools()
        result = []
        for t in tools:
            input_schema = t.get("inputSchema") or {"type": "object", "properties": {}}
            result.append({
                "toolSpec": {
                    "name":        t["name"],
                    "description": t.get("description", ""),
                    "inputSchema": {"json": input_schema},
                }
            })
        return result

    # ── Async internals ───────────────────────────────────────────────────────

    async def _list_tools_async(self) -> list[dict]:
        # Import directly from submodules — avoids mcp/__init__.py which
        # triggers mcp.client.stdio -> mcp.os.win32 on Windows installs.
        from mcp.client.session import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        async with streamablehttp_client(self.server_url) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.list_tools()
                return [t.model_dump() for t in result.tools]

    async def _call_tool_async(self, name: str, arguments: dict) -> Any:
        from mcp.client.session import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        async with streamablehttp_client(self.server_url) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(name, arguments)

                if not result.content:
                    return None

                content = result.content[0]
                text = getattr(content, "text", None)
                if text is None:
                    return None

                # If the server reported a tool-level error, surface it clearly.
                if getattr(result, "isError", False):
                    log.error("MCP tool '%s' returned isError=True: %s", name, text)
                    return {"error": text}

                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    # Plain text response — return as-is so callers can inspect.
                    log.debug("MCP tool '%s' returned non-JSON text: %s", name, text)
                    return text
