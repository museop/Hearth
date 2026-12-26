from __future__ import annotations

import asyncio
import json
import logging
import os
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import Any

from mcp import ClientSession
from mcp.client.sse import sse_client
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client

from app.db import Database
from app.schemas import McpPromptSummary, McpResourceSummary, McpServerResponse, McpToolSummary
from app.tools.registry import ToolDef, ToolRegistry

logger = logging.getLogger(__name__)


@dataclass
class _ConnectedServer:
    server_id: str
    name: str
    stack: AsyncExitStack
    session: ClientSession
    tools: list[McpToolSummary] = field(default_factory=list)
    tool_defs: list[ToolDef] = field(default_factory=list)
    prompts: list[McpPromptSummary] = field(default_factory=list)
    resources: list[McpResourceSummary] = field(default_factory=list)


class McpManager:
    def __init__(self, db: Database, registry: ToolRegistry) -> None:
        self.db = db
        self.registry = registry
        self._connections: dict[str, _ConnectedServer] = {}
        self._errors: dict[str, str] = {}
        self._lock = asyncio.Lock()

    async def startup(self) -> None:
        servers = self.db.list_mcp_servers()
        for srv in servers:
            if srv["enabled"]:
                await self.connect_server(srv["id"])

    async def shutdown(self) -> None:
        async with self._lock:
            for server_id in list(self._connections.keys()):
                await self._disconnect_unlocked(server_id)
            self._sync_registry()

    async def connect_server(self, server_id: str) -> None:
        async with self._lock:
            await self._disconnect_unlocked(server_id)
            cfg = self.db.get_mcp_server(server_id)
            if not cfg or not cfg["enabled"]:
                self._sync_registry()
                return

            stack = AsyncExitStack()
            try:
                transport = cfg["transport"]
                if transport == "stdio":
                    if not cfg["command"]:
                        raise ValueError("stdio transport requires 'command'")
                    env = dict(os.environ)
                    env.update(cfg["env"])
                    params = StdioServerParameters(
                        command=cfg["command"],
                        args=cfg["args"],
                        env=env,
                    )
                    streams = await stack.enter_async_context(stdio_client(params))
                elif transport == "http":
                    if not cfg["url"]:
                        raise ValueError("http transport requires 'url'")
                    http_client = None
                    if cfg["headers"]:
                        import httpx2  # bundled with mcp>=2

                        http_client = await stack.enter_async_context(
                            httpx2.AsyncClient(headers=cfg["headers"])
                        )
                    streams = await stack.enter_async_context(
                        streamable_http_client(cfg["url"], http_client=http_client)
                    )
                elif transport == "sse":
                    if not cfg["url"]:
                        raise ValueError("sse transport requires 'url'")
                    streams = await stack.enter_async_context(
                        sse_client(cfg["url"], headers=cfg["headers"] or None)
                    )
                else:
                    raise ValueError(f"Unsupported transport: {transport}")

                read_stream, write_stream = streams[0], streams[1]
                session = await stack.enter_async_context(ClientSession(read_stream, write_stream))
                await asyncio.wait_for(session.initialize(), timeout=20.0)

                tools_resp = await asyncio.wait_for(session.list_tools(), timeout=20.0)
                summaries: list[McpToolSummary] = []
                tool_defs: list[ToolDef] = []

                for tool in getattr(tools_resp, "tools", []):
                    original_name = tool.name
                    namespaced = f"mcp__{cfg['name']}__{original_name}"
                    desc = getattr(tool, "description", None) or f"MCP tool {original_name} from {cfg['name']}"
                    schema = getattr(tool, "inputSchema", None) or {"type": "object", "properties": {}}
                    if not isinstance(schema, dict):
                        schema = {"type": "object", "properties": {}}

                    summaries.append(
                        McpToolSummary(
                            name=namespaced,
                            original_name=original_name,
                            description=desc,
                        )
                    )
                    tool_defs.append(
                        ToolDef(
                            name=namespaced,
                            description=f"[MCP:{cfg['name']}] {desc}",
                            parameters=schema,
                            risk_level="risky",
                            source=f"mcp:{cfg['name']}",
                            handler=self._make_handler(server_id, original_name),
                        )
                    )

                # Discover MCP prompts (optional capability)
                prompt_summaries: list[McpPromptSummary] = []
                try:
                    prompts_resp = await asyncio.wait_for(session.list_prompts(), timeout=15.0)
                    for p in getattr(prompts_resp, "prompts", []):
                        p_args = [
                            str(getattr(a, "name", ""))
                            for a in (getattr(p, "arguments", None) or [])
                            if getattr(a, "name", None)
                        ]
                        prompt_summaries.append(
                            McpPromptSummary(
                                server_id=server_id,
                                server_name=cfg["name"],
                                name=str(p.name),
                                description=str(getattr(p, "description", None) or ""),
                                arguments=p_args,
                            )
                        )
                except Exception:
                    pass

                # Discover MCP resources (optional capability)
                resource_summaries: list[McpResourceSummary] = []
                try:
                    resources_resp = await asyncio.wait_for(session.list_resources(), timeout=15.0)
                    for res in getattr(resources_resp, "resources", []):
                        resource_summaries.append(
                            McpResourceSummary(
                                server_id=server_id,
                                server_name=cfg["name"],
                                uri=str(res.uri),
                                name=str(getattr(res, "name", None) or res.uri),
                                description=str(getattr(res, "description", None) or ""),
                                mime_type=str(getattr(res, "mimeType", None) or ""),
                            )
                        )
                except Exception:
                    pass

                self._connections[server_id] = _ConnectedServer(
                    server_id=server_id,
                    name=cfg["name"],
                    stack=stack,
                    session=session,
                    tools=summaries,
                    tool_defs=tool_defs,
                    prompts=prompt_summaries,
                    resources=resource_summaries,
                )
                self._errors.pop(server_id, None)
            except Exception as exc:
                logger.warning("Failed to connect MCP server '%s': %s", cfg["name"], exc)
                self._errors[server_id] = str(exc)
                try:
                    await stack.aclose()
                except Exception:
                    pass
            finally:
                self._sync_registry()

    async def disconnect_server(self, server_id: str) -> None:
        async with self._lock:
            await self._disconnect_unlocked(server_id)
            self._errors.pop(server_id, None)
            self._sync_registry()

    async def _disconnect_unlocked(self, server_id: str) -> None:
        conn = self._connections.pop(server_id, None)
        if conn is not None:
            try:
                await conn.stack.aclose()
            except Exception as exc:
                logger.debug("Error closing MCP server '%s': %s", conn.name, exc)

    def _sync_registry(self) -> None:
        all_mcp_tools: list[ToolDef] = []
        has_resources = False
        for conn in self._connections.values():
            all_mcp_tools.extend(conn.tool_defs)
            if conn.resources:
                has_resources = True
        if has_resources:
            all_mcp_tools.append(
                ToolDef(
                    name="read_mcp_resource",
                    description="Read a resource exposed by a connected MCP server by server_name and uri.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "server_name": {"type": "string", "description": "Connected MCP server name."},
                            "uri": {"type": "string", "description": "Resource URI to read."},
                        },
                        "required": ["server_name", "uri"],
                    },
                    risk_level="safe",
                    source="mcp",
                    handler=self._read_resource_tool_handler,
                )
            )
        self.registry.set_mcp_tools(all_mcp_tools)

    async def _read_resource_tool_handler(self, args: dict[str, Any], _workspace_dir: str) -> str:
        server_name = str(args.get("server_name", "")).strip()
        uri = str(args.get("uri", "")).strip()
        if not server_name or not uri:
            return "Error: 'server_name' and 'uri' are required."
        target = next((c for c in self._connections.values() if c.name == server_name), None)
        if target is None:
            return f"Error: MCP server '{server_name}' is not connected."
        return await self.read_resource(target.server_id, uri)

    def list_all_prompts(self) -> list[McpPromptSummary]:
        out: list[McpPromptSummary] = []
        for conn in self._connections.values():
            out.extend(conn.prompts)
        return out

    def list_all_resources(self) -> list[McpResourceSummary]:
        out: list[McpResourceSummary] = []
        for conn in self._connections.values():
            out.extend(conn.resources)
        return out

    async def get_prompt(
        self,
        server_id: str,
        prompt_name: str,
        arguments: dict[str, str] | None = None,
    ) -> str:
        conn = self._connections.get(server_id)
        if conn is None:
            raise ValueError("MCP server is not connected")
        resp = await asyncio.wait_for(
            conn.session.get_prompt(prompt_name, arguments=arguments or None),
            timeout=30.0,
        )
        parts: list[str] = []
        for msg in getattr(resp, "messages", []):
            content = getattr(msg, "content", None)
            if isinstance(content, str):
                parts.append(content)
            elif getattr(content, "text", None):
                parts.append(str(content.text))
            elif content is not None:
                parts.append(str(content))
        return "\n\n".join(parts).strip()

    async def read_resource(self, server_id: str, uri: str) -> str:
        conn = self._connections.get(server_id)
        if conn is None:
            raise ValueError("MCP server is not connected")
        resp = await asyncio.wait_for(conn.session.read_resource(uri), timeout=30.0)
        parts: list[str] = []
        for item in getattr(resp, "contents", []):
            text = getattr(item, "text", None)
            if text is not None:
                parts.append(str(text))
            elif getattr(item, "blob", None) is not None:
                parts.append(f"[binary resource: {getattr(item, 'mimeType', 'application/octet-stream')}]")
            else:
                parts.append(str(item))
        return "\n".join(parts) if parts else "Resource returned empty content."

    def _make_handler(self, server_id: str, original_name: str):
        async def _handler(args: dict[str, Any], _workspace_dir: str) -> str:
            conn = self._connections.get(server_id)
            if conn is None:
                return f"Error: MCP server is not connected."
            res = await asyncio.wait_for(
                conn.session.call_tool(original_name, arguments=args),
                timeout=60.0,
            )
            parts: list[str] = []
            for item in getattr(res, "content", []):
                text = getattr(item, "text", None)
                if text is not None:
                    parts.append(str(text))
                elif hasattr(item, "model_dump"):
                    parts.append(json.dumps(item.model_dump(), ensure_ascii=False))
                else:
                    parts.append(str(item))
            if not parts:
                return "MCP tool returned empty output."
            output = "\n".join(parts)
            if getattr(res, "isError", False):
                return f"MCP Tool Error:\n{output}"
            return output

        return _handler

    def list_server_statuses(self) -> list[McpServerResponse]:
        servers = self.db.list_mcp_servers()
        out: list[McpServerResponse] = []
        for srv in servers:
            conn = self._connections.get(srv["id"])
            out.append(
                McpServerResponse(
                    **srv,
                    connected=conn is not None,
                    error=self._errors.get(srv["id"]),
                    tools=conn.tools if conn else [],
                    prompts=conn.prompts if conn else [],
                    resources=conn.resources if conn else [],
                )
            )
        return out
