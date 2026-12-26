from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app


@pytest.mark.asyncio
async def test_secret_masking_and_preservation_on_update(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "mask.db")
    ctx = app.state.ctx

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Settings api_key masked on GET and preserved when masked value is sent back
        await client.put("/api/settings", json={"api_key": "sk-super-secret-9876"})
        got = (await client.get("/api/settings")).json()
        assert got["has_api_key"] is True
        assert got["api_key"] == "sk••••9876"
        assert "super-secret" not in got["api_key"]

        # Updating another field while passing masked api_key keeps real secret in DB
        await client.put(
            "/api/settings",
            json={"api_key": got["api_key"], "temperature": 0.3},
        )
        assert ctx.db.get_settings().api_key == "sk-super-secret-9876"
        assert ctx.db.get_settings().temperature == 0.3

        # 2. Creating a profile from masked settings inherits real api_key
        prof = (
            await client.post(
                "/api/profiles",
                json={
                    "name": "MaskedClone",
                    "base_url": "https://api.openai.com/v1",
                    "api_key": got["api_key"],
                    "default_model": "gpt-4o",
                },
            )
        ).json()
        assert prof["api_key"] == "sk••••9876"
        assert ctx.db.get_profile(prof["id"]).api_key == "sk-super-secret-9876"

        # 3. MCP env/headers masked on GET and preserved when updating with masked placeholder
        srv = (
            await client.post(
                "/api/mcp/servers",
                json={
                    "name": "sec_srv",
                    "transport": "stdio",
                    "command": "echo",
                    "env": {"API_SECRET": "tok-abcdef-1234", "KEEP": "short"},
                    "enabled": False,
                },
            )
        ).json()
        assert srv["env"]["API_SECRET"] == "to••••1234"
        assert srv["env"]["KEEP"] == "••••••"

        # Update with masked API_SECRET + new plain EXTRA -> preserves real API_SECRET
        await client.put(
            f"/api/mcp/servers/{srv['id']}",
            json={"env": {"API_SECRET": srv["env"]["API_SECRET"], "EXTRA": "new-val-9999"}},
        )
        raw = ctx.db.get_mcp_server(srv["id"])
        assert raw["env"] == {"API_SECRET": "tok-abcdef-1234", "EXTRA": "new-val-9999"}
