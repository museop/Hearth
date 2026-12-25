from __future__ import annotations

from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.llm.client import LLMStreamEvent
from app.main import create_app


class MultimodalSpyLLM:
    def __init__(self) -> None:
        self.received: list[list[dict[str, Any]]] = []

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.7,
        enable_thinking: bool = True,
    ) -> AsyncIterator[LLMStreamEvent]:
        self.received.append(messages)
        yield LLMStreamEvent(kind="content", text="Analyzed attachments.")
        yield LLMStreamEvent(kind="done")


@pytest.mark.asyncio
async def test_text_and_image_attachments_serialization_and_persistence(tmp_path: Path) -> None:
    spy = MultimodalSpyLLM()
    app = create_app(db_path=tmp_path / "att.db", client_factory=lambda _s: spy)  # type: ignore[arg-type]

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        sid = (await client.post("/api/sessions", json={"title": "새 대화"})).json()["id"]

        # 1. Text file attachment -> stays string content with <attached_file>
        r_txt = await client.post(
            f"/api/sessions/{sid}/chat",
            json={
                "content": "Summarize this",
                "attachments": [
                    {
                        "kind": "text",
                        "name": "notes.md",
                        "mime_type": "text/markdown",
                        "content": "# Hello\nSome notes",
                    }
                ],
            },
        )
        assert r_txt.status_code == 200
        user_msg_1 = spy.received[-1][-1]
        assert isinstance(user_msg_1["content"], str)
        assert '<attached_file name="notes.md">' in user_msg_1["content"]

        # 2. Image attachment -> OpenAI multimodal content array with image_url
        data_uri = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        r_img = await client.post(
            f"/api/sessions/{sid}/chat",
            json={
                "content": "What is in this image?",
                "attachments": [
                    {
                        "kind": "image",
                        "name": "pixel.png",
                        "mime_type": "image/png",
                        "content": data_uri,
                    }
                ],
            },
        )
        assert r_img.status_code == 200
        user_msg_2 = spy.received[-1][-1]
        assert isinstance(user_msg_2["content"], list)
        assert user_msg_2["content"][0] == {"type": "text", "text": "What is in this image?"}
        assert user_msg_2["content"][1] == {"type": "image_url", "image_url": {"url": data_uri}}

        # Verify persistence
        msgs = (await client.get(f"/api/sessions/{sid}/messages")).json()
        assert msgs[0]["attachments"][0]["name"] == "notes.md"
        assert msgs[2]["attachments"][0]["kind"] == "image"
