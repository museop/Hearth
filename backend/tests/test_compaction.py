from __future__ import annotations

from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.llm.client import LLMStreamEvent
from app.main import create_app


class FakeUsageLLM:
    def __init__(self) -> None:
        self.received_messages: list[list[dict[str, Any]]] = []
        self.summary_calls = 0

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.7,
    ) -> AsyncIterator[LLMStreamEvent]:
        self.received_messages.append(messages)
        yield LLMStreamEvent(kind="content", text=f"reply #{len(self.received_messages)}")
        yield LLMStreamEvent(
            kind="done",
            usage={"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150},
        )

    async def complete_text(
        self,
        messages: list[dict[str, Any]],
        model: str,
        temperature: float = 0.2,
    ) -> str:
        self.summary_calls += 1
        return "- User discussed project setup and tested tools."


@pytest.mark.asyncio
async def test_usage_sse_and_session_compaction(tmp_path: Path) -> None:
    fake = FakeUsageLLM()
    app = create_app(db_path=tmp_path / "compact.db", client_factory=lambda _s: fake)  # type: ignore[arg-type]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        s = (await client.post("/api/sessions", json={"title": "Compaction Test"})).json()
        sid = s["id"]

        # Send 3 turns (6 messages total)
        last_sse = ""
        for i in range(3):
            resp = await client.post(f"/api/sessions/{sid}/chat", json={"content": f"message {i}"})
            assert resp.status_code == 200
            last_sse = resp.text

        assert "event: usage" in last_sse
        assert '"prompt_tokens": 120' in last_sse

        sessions = (await client.get("/api/sessions")).json()
        assert sessions[0]["prompt_tokens"] == 120
        assert sessions[0]["completion_tokens"] == 30

        # Compact keeping last 2 messages
        comp = await client.post(f"/api/sessions/{sid}/compact", json={"keep_recent": 2})
        assert comp.status_code == 200
        comp_data = comp.json()
        assert comp_data["removed_count"] == 4
        assert comp_data["remaining_count"] == 3  # 1 summary + 2 recent
        assert fake.summary_calls == 1

        msgs = (await client.get(f"/api/sessions/{sid}/messages")).json()
        assert msgs[0]["role"] == "system"
        assert msgs[0]["status"] == "compacted"
        assert "project setup" in msgs[0]["content"]

        # Subsequent turn includes the summary in system context
        await client.post(f"/api/sessions/{sid}/chat", json={"content": "next question"})
        last_sent = fake.received_messages[-1]
        assert any("Summary of earlier conversation" in str(m.get("content", "")) for m in last_sent)
