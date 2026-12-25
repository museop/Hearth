from __future__ import annotations

import json
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app


@pytest.mark.asyncio
async def test_session_search_and_markdown_json_export(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "search.db")
    ctx = app.state.ctx

    s1 = ctx.db.create_session("FastAPI Architecture")
    ctx.db.add_message(s1.id, "user", "Explain SSE streaming")
    ctx.db.add_message(s1.id, "assistant", "SSE uses text/event-stream.", thinking="Quick reasoning")

    s2 = ctx.db.create_session("Grocery List")
    ctx.db.add_message(s2.id, "user", "Buy apples and coffee")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Search by title
        r_title = await client.get("/api/sessions", params={"q": "FastAPI"})
        assert r_title.status_code == 200
        assert [s["id"] for s in r_title.json()] == [s1.id]

        # Search by message body
        r_body = await client.get("/api/sessions", params={"q": "coffee"})
        assert r_body.status_code == 200
        assert [s["id"] for s in r_body.json()] == [s2.id]

        # Non-matching search
        r_none = await client.get("/api/sessions", params={"q": "nonexistent_term_xyz"})
        assert r_none.status_code == 200
        assert r_none.json() == []

        # Markdown export
        r_md = await client.get(f"/api/sessions/{s1.id}/export", params={"format": "markdown"})
        assert r_md.status_code == 200
        assert "text/markdown" in r_md.headers["content-type"]
        assert "# FastAPI Architecture" in r_md.text
        assert "Explain SSE streaming" in r_md.text
        assert "Quick reasoning" in r_md.text

        # JSON export
        r_json = await client.get(f"/api/sessions/{s1.id}/export", params={"format": "json"})
        assert r_json.status_code == 200
        parsed = json.loads(r_json.text)
        assert parsed["session"]["id"] == s1.id
        assert len(parsed["messages"]) == 2
