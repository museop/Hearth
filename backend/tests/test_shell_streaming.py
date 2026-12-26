from __future__ import annotations

import json
from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.llm.client import AssembledToolCall, LLMStreamEvent
from app.main import create_app
from app.tools import local


class ShellStreamLLM:
    def __init__(self) -> None:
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
        if self._step == 1:
            yield LLMStreamEvent(
                kind="done",
                tool_calls=[
                    AssembledToolCall(
                        id="tc_sh_1",
                        name="run_shell",
                        arguments_raw=json.dumps(
                            {
                                "command": "python3 -c \"import time; print('tick1', flush=True); time.sleep(0.05); print('tick2', flush=True)\""
                            }
                        ),
                    )
                ],
            )
        else:
            yield LLMStreamEvent(kind="content", text="Shell finished.")
            yield LLMStreamEvent(kind="done")


@pytest.mark.asyncio
async def test_run_shell_streams_tool_output_delta_over_sse(tmp_path: Path) -> None:
    fake = ShellStreamLLM()
    app = create_app(db_path=tmp_path / "sh.db", client_factory=lambda _s: fake)  # type: ignore[arg-type]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.put(
            "/api/settings",
            json={"workspace_dir": str(tmp_path), "approval_mode": "never"},
        )
        sid = (await client.post("/api/sessions", json={"title": "Shell Stream"})).json()["id"]

        resp = await client.post(f"/api/sessions/{sid}/chat", json={"content": "run script"})
        assert resp.status_code == 200
        assert "event: tool_output_delta" in resp.text
        assert "tick1" in resp.text
        assert "tick2" in resp.text


@pytest.mark.asyncio
async def test_run_shell_timeout_returns_error(tmp_path: Path) -> None:
    res = await local.run_shell(
        {"command": "python3 -c \"import time; time.sleep(3)\"", "timeout": 1},
        str(tmp_path),
    )
    assert "timed out" in res
