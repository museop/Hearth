from __future__ import annotations

import json
from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.llm.client import AssembledToolCall, LLMStreamEvent
from app.main import create_app


class FileOpsLLM:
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
                        id="tc_cp_edit",
                        name="edit_file",
                        arguments_raw=json.dumps(
                            {"path": "existing.txt", "target": "original", "replacement": "modified"}
                        ),
                    ),
                    AssembledToolCall(
                        id="tc_cp_create",
                        name="write_file",
                        arguments_raw=json.dumps({"path": "brand_new.txt", "content": "fresh"}),
                    ),
                ],
            )
        else:
            yield LLMStreamEvent(kind="content", text="Updated files.")
            yield LLMStreamEvent(kind="done")


@pytest.mark.asyncio
async def test_file_checkpoints_capture_and_revert(tmp_path: Path) -> None:
    existing_file = tmp_path / "existing.txt"
    existing_file.write_text("original content", encoding="utf-8")

    fake = FileOpsLLM()
    app = create_app(db_path=tmp_path / "cp.db", client_factory=lambda _s: fake)  # type: ignore[arg-type]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.put(
            "/api/settings",
            json={"workspace_dir": str(tmp_path), "approval_mode": "never"},
        )
        sid = (await client.post("/api/sessions", json={"title": "Checkpoint"})).json()["id"]

        r = await client.post(f"/api/sessions/{sid}/chat", json={"content": "edit and create"})
        assert r.status_code == 200

        assert existing_file.read_text(encoding="utf-8") == "modified content"
        new_file = tmp_path / "brand_new.txt"
        assert new_file.read_text(encoding="utf-8") == "fresh"

        cps = (await client.get(f"/api/sessions/{sid}/checkpoints")).json()
        by_id = {c["tool_call_id"]: c for c in cps}
        assert by_id["tc_cp_edit"]["existed"] is True
        assert by_id["tc_cp_edit"]["reverted"] is False
        assert by_id["tc_cp_create"]["existed"] is False

        # Revert edited file -> restores original content
        rev1 = await client.post("/api/checkpoints/tc_cp_edit/revert")
        assert rev1.status_code == 200
        assert rev1.json()["reverted"] is True
        assert existing_file.read_text(encoding="utf-8") == "original content"

        # Revert newly created file -> removes file
        rev2 = await client.post("/api/checkpoints/tc_cp_create/revert")
        assert rev2.status_code == 200
        assert rev2.json()["reverted"] is True
        assert not new_file.exists()
