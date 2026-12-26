from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app


@pytest.mark.asyncio
async def test_ollama_ps_unload_and_preload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode()) if request.content else None
        calls.append((request.method, str(request.url), body))
        if request.url.path == "/api/ps":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": "qwen3:8b",
                            "size": 5_200_000_000,
                            "size_vram": 5_200_000_000,
                            "expires_at": "2026-12-26T08:00:00Z",
                        }
                    ]
                },
            )
        if request.url.path == "/api/generate":
            return httpx.Response(200, json={"done": True})
        return httpx.Response(404)

    mock_transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient

    def patched_client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = mock_transport
        return real_async_client(*args, **kwargs)

    monkeypatch.setattr("app.routers.ollama.httpx.AsyncClient", patched_client)

    app = create_app(db_path=tmp_path / "ollama.db")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        ps = await client.get("/api/ollama/ps")
        assert ps.status_code == 200
        data = ps.json()
        assert data["available"] is True
        assert data["origin"] == "http://127.0.0.1:11434"
        assert len(data["models"]) == 1
        assert data["models"][0]["name"] == "qwen3:8b"

        pre = await client.post("/api/ollama/preload", json={"model": "qwen3:8b", "keep_alive": -1})
        assert pre.status_code == 200
        assert calls[-1][2] == {"model": "qwen3:8b", "keep_alive": -1}

        unl = await client.post("/api/ollama/unload", json={"model": "qwen3:8b"})
        assert unl.status_code == 200
        assert calls[-1][2] == {"model": "qwen3:8b", "keep_alive": 0}
