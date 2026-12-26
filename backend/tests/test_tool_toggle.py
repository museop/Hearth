from __future__ import annotations

import json
from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.llm.client import AssembledToolCall, LLMStreamEvent
from app.main import create_app


class ToolSpyLLM:
    def __init__(self, force_disabled_call: bool = False) -> None:
        self.received_tools: list[list[str]] = []
        self._force_disabled_call = force_disabled_call
        self._step = 0

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.7,
        enable_thinking: bool = True,
    ) -> AsyncIterator[LLMStreamEvent]:
        self._step += 1
        names = [t["function"]["name"] for t in (tools or [])]
        self.received_tools.append(names)
        if self._force_disabled_call and self._step == 1:
            yield LLMStreamEvent(
                kind="done",
                tool_calls=[
                    AssembledToolCall(
                        id="tc_dis_1",
                        name="web_search",
                        arguments_raw=json.dumps({"query": "test"}),
                    )
                ],
            )
        else:
            yield LLMStreamEvent(kind="content", text="done")
            yield LLMStreamEvent(kind="done")


@pytest.mark.asyncio
async def test_disabled_tools_excluded_from_schema_and_execution(tmp_path: Path) -> None:
    spy = ToolSpyLLM(force_disabled_call=True)
    app = create_app(db_path=tmp_path / "toggle.db", client_factory=lambda _s: spy)  # type: ignore[arg-type]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Disable web_search and run_shell
        upd = await client.put(
            "/api/settings",
            json={"disabled_tools": ["web_search", "run_shell"], "approval_mode": "never"},
        )
        assert upd.status_code == 200
        assert upd.json()["disabled_tools"] == ["web_search", "run_shell"]

        # GET /api/tools reflects enabled flags
        tools_list = (await client.get("/api/tools")).json()
        by_name = {t["name"]: t["enabled"] for t in tools_list}
        assert by_name["web_search"] is False
        assert by_name["run_shell"] is False
        assert by_name["read_file"] is True

        # Chat turn excludes disabled tools from LLM schema AND blocks hallucinated invocation
        sid = (await client.post("/api/sessions", json={"title": "Toggle"})).json()["id"]
        r = await client.post(f"/api/sessions/{sid}/chat", json={"content": "hello"})
        assert r.status_code == 200
        assert "web_search" not in spy.received_tools[0]
        assert "run_shell" not in spy.received_tools[0]
        assert "read_file" in spy.received_tools[0]

        msgs = (await client.get(f"/api/sessions/{sid}/messages")).json()
        tool_msgs = [m for m in msgs if m.get("role") == "tool"]
        assert len(tool_msgs) == 1
        assert "currently disabled" in tool_msgs[0]["content"]
        assert tool_msgs[0]["status"] == "error"
