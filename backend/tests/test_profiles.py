from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app


@pytest.mark.asyncio
async def test_provider_profiles_crud_and_activate(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "profiles.db")
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Seeded default profile matches initial settings
        profiles_resp = await client.get("/api/profiles")
        assert profiles_resp.status_code == 200
        profiles = profiles_resp.json()
        assert len(profiles) == 1
        default_profile = profiles[0]

        settings = (await client.get("/api/settings")).json()
        assert settings["active_profile_id"] == default_profile["id"]

        # 2. Create a second profile (OpenAI)
        create_resp = await client.post(
            "/api/profiles",
            json={
                "name": "OpenAI",
                "base_url": "https://api.openai.com/v1",
                "api_key": "sk-test-123",
                "default_model": "gpt-4o-mini",
            },
        )
        assert create_resp.status_code == 201
        openai_profile = create_resp.json()

        # Duplicate name -> 409
        dup_resp = await client.post(
            "/api/profiles",
            json={
                "name": "OpenAI",
                "base_url": "https://api.openai.com/v1",
                "api_key": "sk-dup",
                "default_model": "gpt-4o",
            },
        )
        assert dup_resp.status_code == 409

        # 3. Activate the new profile with model override
        act_resp = await client.post(
            f"/api/profiles/{openai_profile['id']}/activate",
            json={"model": "gpt-4o"},
        )
        assert act_resp.status_code == 200
        active_settings = act_resp.json()
        assert active_settings["active_profile_id"] == openai_profile["id"]
        assert active_settings["base_url"] == "https://api.openai.com/v1"
        assert "••••" in active_settings["api_key"]
        assert app.state.ctx.db.get_settings().api_key == "sk-test-123"
        assert active_settings["model"] == "gpt-4o"

        # 4. Updating active profile syncs active settings
        upd_resp = await client.put(
            f"/api/profiles/{openai_profile['id']}",
            json={"default_model": "gpt-4.1-mini"},
        )
        assert upd_resp.status_code == 200
        synced = (await client.get("/api/settings")).json()
        assert synced["model"] == "gpt-4.1-mini"

        # 5. Explicitly clearing active_profile_id via PUT /api/settings works
        clear_resp = await client.put("/api/settings", json={"active_profile_id": None})
        assert clear_resp.status_code == 200
        assert clear_resp.json()["active_profile_id"] is None

        # Re-activate then delete active profile -> clears active_profile_id cleanly
        await client.post(f"/api/profiles/{openai_profile['id']}/activate")
        del_resp = await client.delete(f"/api/profiles/{openai_profile['id']}")
        assert del_resp.status_code == 204
        after_del = (await client.get("/api/settings")).json()
        assert after_del["active_profile_id"] is None
