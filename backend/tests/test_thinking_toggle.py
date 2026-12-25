from __future__ import annotations

from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.llm.client import LLMStreamEvent
from app.main import create_app


class ThinkingSpyLLM:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.7,
        enable_thinking: bool = True,
    ) -> AsyncIterator[LLMStreamEvent]:
        self.calls.append({"messages": messages, "enable_thinking": enable_thinking})
        yield LLMStreamEvent(kind="content", text="fast answer")
        yield LLMStreamEvent(kind="done")


@pytest.mark.asyncio
async def test_thinking_toggle_propagates_to_llm_and_qwen3_hint(tmp_path: Path) -> None:
    spy = ThinkingSpyLLM()
    app = create_app(db_path=tmp_path / "think.db", client_factory=lambda _s: spy)  # type: ignore[arg-type]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        sid = (await client.post("/api/sessions", json={"title": "Think"})).json()["id"]

        r_off = await client.post(
            f"/api/sessions/{sid}/chat",
            json={"content": "2+2?", "enable_thinking": False},
        )
        assert r_off.status_code == 200
        assert spy.calls[-1]["enable_thinking"] is False
        sys_msg = spy.calls[-1]["messages"][0]["content"]
        assert "/no_think" in sys_msg

        # Stored user message remains clean
        msgs = (await client.get(f"/api/sessions/{sid}/messages")).json()
        assert msgs[0]["content"] == "2+2?"

        # Re-enabling thinking does not inject /no_think
        r_on = await client.post(
            f"/api/sessions/{sid}/chat",
            json={"content": "solve hard puzzle", "enable_thinking": True},
        )
        assert r_on.status_code == 200
        assert spy.calls[-1]["enable_thinking"] is True
        assert "/no_think" not in spy.calls[-1]["messages"][0]["content"]
