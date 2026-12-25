from __future__ import annotations

import json
from pathlib import Path
from typing import Any, AsyncIterator

import pytest

from app.llm.client import AssembledToolCall, LLMStreamEvent
from app.main import create_app
from app.schemas import ApprovalDecision, SettingsUpdate


class ScriptedLLM:
    def __init__(self, turns: list[list[LLMStreamEvent]]) -> None:
        self._turns = list(turns)

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.7,
    ) -> AsyncIterator[LLMStreamEvent]:
        for ev in self._turns.pop(0):
            yield ev


@pytest.mark.asyncio
async def test_approval_diff_preview_and_session_allow(tmp_path: Path) -> None:
    (tmp_path / "app.txt").write_text("hello\nworld\n", encoding="utf-8")

    fake = ScriptedLLM(
        turns=[
            # 1st turn: edit_file -> should include diff_preview and trigger approval
            [
                LLMStreamEvent(
                    kind="done",
                    tool_calls=[
                        AssembledToolCall(
                            id="tc_edit_1",
                            name="edit_file",
                            arguments_raw=json.dumps(
                                {"path": "app.txt", "target": "world", "replacement": "hearth"}
                            ),
                        )
                    ],
                )
            ],
            # 2nd turn: another edit_file -> should be auto-allowed for this session!
            [
                LLMStreamEvent(
                    kind="done",
                    tool_calls=[
                        AssembledToolCall(
                            id="tc_edit_2",
                            name="edit_file",
                            arguments_raw=json.dumps(
                                {"path": "app.txt", "target": "hello", "replacement": "hi"}
                            ),
                        )
                    ],
                )
            ],
            [
                LLMStreamEvent(kind="content", text="Both edits applied."),
                LLMStreamEvent(kind="done"),
            ],
        ]
    )

    app = create_app(db_path=tmp_path / "diff.db", client_factory=lambda _s: fake)  # type: ignore[arg-type]
    ctx = app.state.ctx
    ctx.db.update_settings(SettingsUpdate(workspace_dir=str(tmp_path), approval_mode="risky_only"))
    session = ctx.db.create_session("Diff test")

    approval_events: list[dict[str, Any]] = []
    async for ev_name, data in ctx.agent.run_turn(session.id, "Update app.txt twice"):
        if ev_name == "approval_required":
            approval_events.append(data)
            ctx.approvals.resolve(
                data["approval_id"],
                ApprovalDecision(approved=True, allow_for_session=True),
            )

    # Only the first edit_file should have prompted; second was auto-allowed for session
    assert len(approval_events) == 1
    diff = approval_events[0].get("diff_preview") or ""
    assert "-world" in diff
    assert "+hearth" in diff
    assert (tmp_path / "app.txt").read_text(encoding="utf-8") == "hi\nhearth\n"
