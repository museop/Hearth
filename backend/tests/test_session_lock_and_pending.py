from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.llm.client import AssembledToolCall, LLMStreamEvent
from app.main import create_app
from app.schemas import SettingsUpdate


class PausingApprovalLLM:
    def __init__(self) -> None:
        self._step = 0

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.7,
    ) -> AsyncIterator[LLMStreamEvent]:
        self._step += 1
        if self._step == 1:
            yield LLMStreamEvent(
                kind="done",
                tool_calls=[
                    AssembledToolCall(
                        id="tc_lock_1",
                        name="write_file",
                        arguments_raw=json.dumps({"path": "locked.txt", "content": "ok"}),
                    )
                ],
            )
        else:
            yield LLMStreamEvent(kind="content", text="Completed after approval.")
            yield LLMStreamEvent(kind="done")


@pytest.mark.asyncio
async def test_session_lock_409_and_pending_approval_restore(tmp_path: Path) -> None:
    fake = PausingApprovalLLM()
    app = create_app(db_path=tmp_path / "lock.db", client_factory=lambda _s: fake)  # type: ignore[arg-type]
    ctx = app.state.ctx
    ctx.db.update_settings(SettingsUpdate(workspace_dir=str(tmp_path), approval_mode="risky_only"))

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        sid = (await client.post("/api/sessions", json={"title": "Lock"})).json()["id"]

        # Start first turn as a background task that will pause at approval_required
        collected: list[tuple[str, dict[str, Any]]] = []
        waiting_event = asyncio.Event()

        async def run_first() -> None:
            async for ev, data in ctx.agent.run_turn(sid, "Create locked.txt"):
                collected.append((ev, data))
                if ev == "approval_required":
                    waiting_event.set()

        task = asyncio.create_task(run_first())
        await asyncio.wait_for(waiting_event.wait(), timeout=5.0)

        # Concurrent chat request on same session returns 409 Conflict
        conflict = await client.post(f"/api/sessions/{sid}/chat", json={"content": "duplicate"})
        assert conflict.status_code == 409

        # GET /pending exposes running=True and the pending approval for reload restoration
        pending_resp = await client.get(f"/api/sessions/{sid}/pending")
        assert pending_resp.status_code == 200
        pending = pending_resp.json()
        assert pending["running"] is True
        assert len(pending["pending_approvals"]) == 1
        approval_id = pending["pending_approvals"][0]["approval_id"]
        assert pending["pending_approvals"][0]["tool_name"] == "write_file"
        assert "+ok" in (pending["pending_approvals"][0]["diff_preview"] or "")

        # Resolve approval via REST endpoint -> first turn finishes cleanly
        res_resp = await client.post(f"/api/approvals/{approval_id}", json={"approved": True})
        assert res_resp.status_code == 200

        await asyncio.wait_for(task, timeout=5.0)
        assert (tmp_path / "locked.txt").read_text(encoding="utf-8") == "ok"

        after = (await client.get(f"/api/sessions/{sid}/pending")).json()
        assert after["running"] is False
        assert after["pending_approvals"] == []
