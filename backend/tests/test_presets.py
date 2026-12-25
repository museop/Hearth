from __future__ import annotations

from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.llm.client import LLMStreamEvent
from app.main import create_app


class SystemSpyLLM:
    def __init__(self) -> None:
        self.system_prompts: list[str] = []

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.7,
        enable_thinking: bool = True,
    ) -> AsyncIterator[LLMStreamEvent]:
        self.system_prompts.append(str(messages[0]["content"]))
        yield LLMStreamEvent(kind="content", text="ok")
        yield LLMStreamEvent(kind="done")


@pytest.mark.asyncio
async def test_prompt_presets_crud_and_session_system_prompt(tmp_path: Path) -> None:
    spy = SystemSpyLLM()
    app = create_app(db_path=tmp_path / "presets.db", client_factory=lambda _s: spy)  # type: ignore[arg-type]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Default presets are seeded
        presets = (await client.get("/api/presets")).json()
        cmds = {p["command"] for p in presets}
        assert {"review", "summarize", "translate"}.issubset(cmds)

        # 2. Create custom preset
        created = await client.post(
            "/api/presets",
            json={"command": "commit", "title": "커밋 메시지", "content": "git diff를 보고 커밋 메시지를 써줘."},
        )
        assert created.status_code == 201
        pid = created.json()["id"]

        # Duplicate command -> 409
        dup = await client.post(
            "/api/presets",
            json={"command": "commit", "title": "중복", "content": "dup"},
        )
        assert dup.status_code == 409

        # Update & Delete
        upd = await client.put(f"/api/presets/{pid}", json={"title": "커밋 작성"})
        assert upd.status_code == 200
        assert upd.json()["title"] == "커밋 작성"
        assert (await client.delete(f"/api/presets/{pid}")).status_code == 204

        # 3. Session-level system prompt override
        sid = (await client.post("/api/sessions", json={"title": "Custom Persona"})).json()["id"]
        patch = await client.patch(
            f"/api/sessions/{sid}",
            json={"system_prompt": "You are a strict Rust compiler expert."},
        )
        assert patch.status_code == 200
        assert patch.json()["system_prompt"] == "You are a strict Rust compiler expert."

        await client.post(f"/api/sessions/{sid}/chat", json={"content": "hi"})
        assert "strict Rust compiler expert" in spy.system_prompts[-1]
