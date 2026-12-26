from __future__ import annotations

from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.llm.client import LLMStreamEvent
from app.main import create_app


class PromptSpyLLM:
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
async def test_workspace_instructions_auto_load_and_priority(tmp_path: Path) -> None:
    (tmp_path / "AGENTS.md").write_text("Use pytest for all backend tests.", encoding="utf-8")

    spy = PromptSpyLLM()
    app = create_app(db_path=tmp_path / "inst.db", client_factory=lambda _s: spy)  # type: ignore[arg-type]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.put(
            "/api/settings",
            json={"workspace_dir": str(tmp_path), "load_workspace_instructions": True},
        )
        sid = (await client.post("/api/sessions", json={"title": "Inst"})).json()["id"]

        # Loads AGENTS.md when .hearth.md is absent
        info1 = (await client.get("/api/workspace/instructions")).json()
        assert info1["filename"] == "AGENTS.md"
        assert info1["enabled"] is True

        await client.post(f"/api/sessions/{sid}/chat", json={"content": "hi"})
        assert "Project instructions (AGENTS.md):" in spy.system_prompts[-1]
        assert "Use pytest for all backend tests." in spy.system_prompts[-1]

        # .hearth.md takes precedence over AGENTS.md
        (tmp_path / ".hearth.md").write_text("Prefer Hearth-specific rules.", encoding="utf-8")
        info2 = (await client.get("/api/workspace/instructions")).json()
        assert info2["filename"] == ".hearth.md"
        await client.post(f"/api/sessions/{sid}/chat", json={"content": "hi again"})
        assert "Project instructions (.hearth.md):" in spy.system_prompts[-1]
        assert "Prefer Hearth-specific rules." in spy.system_prompts[-1]

        # Disabling toggle omits workspace instructions
        await client.put("/api/settings", json={"load_workspace_instructions": False})
        info3 = (await client.get("/api/workspace/instructions")).json()
        assert info3["filename"] is None
        assert info3["enabled"] is False
        await client.post(f"/api/sessions/{sid}/chat", json={"content": "hi 3"})
        assert "Prefer Hearth-specific rules." not in spy.system_prompts[-1]
