from __future__ import annotations

from contextlib import AsyncExitStack
from pathlib import Path
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.mcp.manager import _ConnectedServer
from app.schemas import McpPromptSummary, McpResourceSummary


class FakeMcpSession:
    async def get_prompt(self, name: str, arguments: dict[str, str] | None = None):
        return SimpleNamespace(
            messages=[
                SimpleNamespace(content=SimpleNamespace(text=f"Prompt {name} with {arguments or {}}"))
            ]
        )

    async def read_resource(self, uri: str):
        return SimpleNamespace(
            contents=[SimpleNamespace(text=f"Contents of {uri}")]
        )


@pytest.mark.asyncio
async def test_mcp_prompts_and_resources_endpoints_and_tool(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "mcp_pr.db")
    ctx = app.state.ctx

    conn = _ConnectedServer(
        server_id="srv-1",
        name="docs_mcp",
        stack=AsyncExitStack(),
        session=FakeMcpSession(),  # type: ignore[arg-type]
        prompts=[
            McpPromptSummary(
                server_id="srv-1",
                server_name="docs_mcp",
                name="audit",
                description="Audit project docs",
            )
        ],
        resources=[
            McpResourceSummary(
                server_id="srv-1",
                server_name="docs_mcp",
                uri="docs://guide",
                name="Guide",
                mime_type="text/markdown",
            )
        ],
    )
    ctx.mcp._connections["srv-1"] = conn
    ctx.mcp._sync_registry()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        prompts = (await client.get("/api/mcp/prompts")).json()
        assert len(prompts) == 1
        assert prompts[0]["name"] == "audit"

        rendered = (await client.post("/api/mcp/servers/srv-1/prompts/audit", json={})).json()
        assert "Prompt audit" in rendered["text"]

        resources = (await client.get("/api/mcp/resources")).json()
        assert len(resources) == 1
        assert resources[0]["uri"] == "docs://guide"

        read_res = (
            await client.post("/api/mcp/servers/srv-1/resources/read", json={"uri": "docs://guide"})
        ).json()
        assert read_res["content"] == "Contents of docs://guide"

        # Bridge tool registered automatically in ToolRegistry
        tool_out = await ctx.registry.execute(
            "read_mcp_resource",
            {"server_name": "docs_mcp", "uri": "docs://guide"},
            str(tmp_path),
        )
        assert tool_out == "Contents of docs://guide"
