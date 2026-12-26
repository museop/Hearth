from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app


@pytest.mark.asyncio
async def test_mcp_server_crud_with_env_and_headers(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "mcp.db")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Create disabled stdio server with env
        r1 = await client.post(
            "/api/mcp/servers",
            json={
                "name": "github_mcp",
                "transport": "stdio",
                "command": "npx",
                "args": ["-y", "@modelcontextprotocol/server-github"],
                "env": {"GITHUB_TOKEN": "ghp_secret"},
                "enabled": False,
            },
        )
        assert r1.status_code == 201
        srv = r1.json()
        assert "••••" in srv["env"]["GITHUB_TOKEN"]
        assert app.state.ctx.db.get_mcp_server(srv["id"])["env"] == {"GITHUB_TOKEN": "ghp_secret"}
        assert srv["enabled"] is False
        assert srv["connected"] is False

        # Update to HTTP transport with headers
        r_upd = await client.put(
            f"/api/mcp/servers/{srv['id']}",
            json={
                "transport": "http",
                "url": "http://127.0.0.1:9999/mcp",
                "headers": {"Authorization": "Bearer test-token"},
                "enabled": False,
            },
        )
        assert r_upd.status_code == 200
        upd = r_upd.json()
        assert upd["transport"] == "http"
        assert upd["url"] == "http://127.0.0.1:9999/mcp"
        assert "••••" in upd["headers"]["Authorization"]
        assert app.state.ctx.db.get_mcp_server(srv["id"])["headers"] == {
            "Authorization": "Bearer test-token"
        }

        # Duplicate name check
        r_second = await client.post(
            "/api/mcp/servers",
            json={"name": "other_mcp", "transport": "http", "url": "http://127.0.0.1:9998/mcp", "enabled": False},
        )
        assert r_second.status_code == 201
        r_dup = await client.put(
            f"/api/mcp/servers/{r_second.json()['id']}",
            json={"name": "github_mcp"},
        )
        assert r_dup.status_code == 409

        # Delete
        r_del = await client.delete(f"/api/mcp/servers/{srv['id']}")
        assert r_del.status_code == 204
