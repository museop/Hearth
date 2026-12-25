from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.llm.client import AssembledToolCall, LLMStreamEvent
from app.main import create_app
from app.schemas import ApprovalDecision, Settings, SettingsUpdate


class FakeLLMClient:
    """Scripted multi-turn LLM client for testing agent loops and approvals."""

    def __init__(self, turns: list[list[LLMStreamEvent]]) -> None:
        self._turns = list(turns)
        self.received_messages: list[list[dict[str, Any]]] = []

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.7,
    ) -> AsyncIterator[LLMStreamEvent]:
        self.received_messages.append(messages)
        events = self._turns.pop(0)
        for ev in events:
            yield ev


@pytest.mark.asyncio
async def test_agent_loop_safe_tool_and_hitl_approval(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    (tmp_path / "readme.txt").write_text("secret-code-42", encoding="utf-8")

    fake = FakeLLMClient(
        turns=[
            # Step 1: Model thinks, calls safe read_file
            [
                LLMStreamEvent(kind="thinking", text="Need to read readme.txt first."),
                LLMStreamEvent(
                    kind="done",
                    tool_calls=[
                        AssembledToolCall(
                            id="call_read_1",
                            name="read_file",
                            arguments_raw=json.dumps({"path": "readme.txt"}),
                        )
                    ],
                ),
            ],
            # Step 2: Model calls risky write_file (requires approval)
            [
                LLMStreamEvent(
                    kind="done",
                    tool_calls=[
                        AssembledToolCall(
                            id="call_write_1",
                            name="write_file",
                            arguments_raw=json.dumps({"path": "out.txt", "content": "copied: secret-code-42"}),
                        )
                    ],
                )
            ],
            # Step 3: Final response
            [
                LLMStreamEvent(kind="content", text="Done! Wrote out.txt."),
                LLMStreamEvent(kind="done"),
            ],
        ]
    )

    app = create_app(db_path=db_path, client_factory=lambda _s: fake)  # type: ignore[arg-type]
    ctx = app.state.ctx
    ctx.db.update_settings(SettingsUpdate(workspace_dir=str(tmp_path), approval_mode="risky_only"))
    session = ctx.db.create_session("새 대화")

    events: list[tuple[str, dict[str, Any]]] = []
    async for ev_name, data in ctx.agent.run_turn(session.id, "Copy readme.txt into out.txt"):
        events.append((ev_name, data))
        if ev_name == "approval_required":
            assert data["tool_name"] == "write_file"
            # Resolve approval inline asynchronously
            ctx.approvals.resolve(data["approval_id"], ApprovalDecision(approved=True))

    event_names = [e[0] for e in events]
    assert "session_updated" in event_names
    assert "thinking_delta" in event_names
    assert "approval_required" in event_names
    assert "approval_resolved" in event_names
    assert event_names[-1] == "done"

    assert (tmp_path / "out.txt").read_text(encoding="utf-8") == "copied: secret-code-42"

    persisted = ctx.db.list_messages(session.id)
    roles = [m.role for m in persisted]
    assert roles == ["user", "assistant", "tool", "assistant", "tool", "assistant"]
    assert persisted[1].thinking == "Need to read readme.txt first."
    assert persisted[5].content == "Done! Wrote out.txt."


@pytest.mark.asyncio
async def test_agent_loop_rejection_prevents_execution(tmp_path: Path) -> None:
    db_path = tmp_path / "test_reject.db"
    fake = FakeLLMClient(
        turns=[
            [
                LLMStreamEvent(
                    kind="done",
                    tool_calls=[
                        AssembledToolCall(
                            id="call_write_reject",
                            name="write_file",
                            arguments_raw=json.dumps({"path": "danger.txt", "content": "nope"}),
                        )
                    ],
                )
            ],
            [
                LLMStreamEvent(kind="content", text="Understood, I did not write the file."),
                LLMStreamEvent(kind="done"),
            ],
        ]
    )

    app = create_app(db_path=db_path, client_factory=lambda _s: fake)  # type: ignore[arg-type]
    ctx = app.state.ctx
    ctx.db.update_settings(SettingsUpdate(workspace_dir=str(tmp_path), approval_mode="risky_only"))
    session = ctx.db.create_session("Test")

    async for ev_name, data in ctx.agent.run_turn(session.id, "Write danger.txt"):
        if ev_name == "approval_required":
            ctx.approvals.resolve(
                data["approval_id"],
                ApprovalDecision(approved=False, reason="Do not create files"),
            )

    assert not (tmp_path / "danger.txt").exists()
    persisted = ctx.db.list_messages(session.id)
    tool_msgs = [m for m in persisted if m.role == "tool"]
    assert len(tool_msgs) == 1
    assert tool_msgs[0].status == "rejected"
    assert "Do not create files" in tool_msgs[0].content


@pytest.mark.asyncio
async def test_rest_api_sessions_settings_and_sse(tmp_path: Path) -> None:
    db_path = tmp_path / "api.db"
    fake = FakeLLMClient(
        turns=[
            [
                LLMStreamEvent(kind="thinking", text="Quick thought"),
                LLMStreamEvent(kind="content", text="Hello from SSE!"),
                LLMStreamEvent(kind="done"),
            ]
        ]
    )
    app = create_app(db_path=db_path, client_factory=lambda _s: fake)  # type: ignore[arg-type]

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        health = await client.get("/api/health")
        assert health.status_code == 200

        s_resp = await client.post("/api/sessions", json={"title": "새 대화"})
        assert s_resp.status_code == 201
        session_id = s_resp.json()["id"]

        put_cfg = await client.put("/api/settings", json={"model": "qwen3:8b", "temperature": 0.4})
        assert put_cfg.status_code == 200
        assert put_cfg.json()["temperature"] == 0.4

        tools_resp = await client.get("/api/tools")
        assert tools_resp.status_code == 200
        tool_names = {t["name"] for t in tools_resp.json()}
        assert {"read_file", "write_file", "run_shell", "web_search", "fetch_url"}.issubset(tool_names)

        sse_resp = await client.post(
            f"/api/sessions/{session_id}/chat",
            json={"content": "Hi"},
        )
        assert sse_resp.status_code == 200
        body = sse_resp.text
        assert "event: thinking_delta" in body
        assert "event: content_delta" in body
        assert "Hello from SSE!" in body

        msgs_resp = await client.get(f"/api/sessions/{session_id}/messages")
        assert msgs_resp.status_code == 200
        msgs = msgs_resp.json()
        assert len(msgs) == 2
        assert msgs[1]["thinking"] == "Quick thought"
        assert msgs[1]["content"] == "Hello from SSE!"
