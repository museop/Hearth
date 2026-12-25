from __future__ import annotations

from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.llm.client import LLMStreamEvent
from app.main import create_app


class CountingLLM:
    def __init__(self) -> None:
        self.calls = 0

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.7,
    ) -> AsyncIterator[LLMStreamEvent]:
        self.calls += 1
        last_user = next(m["content"] for m in reversed(messages) if m["role"] == "user")
        yield LLMStreamEvent(kind="content", text=f"v{self.calls}:{last_user}")
        yield LLMStreamEvent(kind="done")


@pytest.mark.asyncio
async def test_regenerate_and_truncate_edit_resend(tmp_path: Path) -> None:
    fake = CountingLLM()
    app = create_app(db_path=tmp_path / "regen.db", client_factory=lambda _s: fake)  # type: ignore[arg-type]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        sid = (await client.post("/api/sessions", json={"title": "Regen"})).json()["id"]

        # Turn 1
        r1 = await client.post(f"/api/sessions/{sid}/chat", json={"content": "hello"})
        assert r1.status_code == 200
        msgs = (await client.get(f"/api/sessions/{sid}/messages")).json()
        assert [m["content"] for m in msgs] == ["hello", "v1:hello"]
        first_user_id = msgs[0]["id"]

        # Regenerate replaces v1:hello with v2:hello while keeping original user message id
        r_regen = await client.post(f"/api/sessions/{sid}/regenerate")
        assert r_regen.status_code == 200
        assert "v2:hello" in r_regen.text
        msgs2 = (await client.get(f"/api/sessions/{sid}/messages")).json()
        assert len(msgs2) == 2
        assert msgs2[0]["id"] == first_user_id
        assert msgs2[1]["content"] == "v2:hello"

        # Truncate from first user message inclusive, then resend edited prompt
        trunc = await client.post(
            f"/api/sessions/{sid}/truncate",
            json={"message_id": first_user_id, "inclusive": True},
        )
        assert trunc.status_code == 200
        assert trunc.json() == []

        r_edit = await client.post(f"/api/sessions/{sid}/chat", json={"content": "updated prompt"})
        assert r_edit.status_code == 200
        msgs3 = (await client.get(f"/api/sessions/{sid}/messages")).json()
        assert [m["content"] for m in msgs3] == ["updated prompt", "v3:updated prompt"]
