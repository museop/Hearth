from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app


class FakeEmbeddingClient:
    """Deterministic keyword-axis embedder for testing cosine similarity ranking."""

    async def embed_texts(self, texts: list[str], model: str) -> list[list[float]]:
        vectors: list[list[float]] = []
        for t in texts:
            low = t.lower()
            vectors.append(
                [
                    1.0 if any(k in low for k in ("auth", "token", "login", "password")) else 0.05,
                    1.0 if any(k in low for k in ("sqlite", "database", "schema", "table")) else 0.05,
                    1.0 if any(k in low for k in ("react", "tailwind", "button", "modal")) else 0.05,
                ]
            )
        return vectors


@pytest.mark.asyncio
async def test_rag_workspace_index_and_semantic_search(tmp_path: Path) -> None:
    ws = tmp_path / "repo"
    ws.mkdir()
    (ws / "auth.md").write_text("User login and JWT token authentication flow.", encoding="utf-8")
    (ws / "db.md").write_text("SQLite database schema and table migration notes.", encoding="utf-8")
    (ws / "ui.md").write_text("React modal component styled with Tailwind CSS.", encoding="utf-8")

    fake = FakeEmbeddingClient()
    app = create_app(db_path=tmp_path / "rag.db", client_factory=lambda _s: fake)  # type: ignore[arg-type]
    ctx = app.state.ctx

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.put(
            "/api/settings",
            json={"workspace_dir": str(ws), "embedding_model": "nomic-embed-text"},
        )

        # Before indexing -> chunk_count is 0
        st0 = (await client.get("/api/rag/status")).json()
        assert st0["chunk_count"] == 0

        # Index workspace
        idx = await client.post("/api/rag/index")
        assert idx.status_code == 200
        st1 = idx.json()
        assert st1["file_count"] == 3
        assert st1["chunk_count"] == 3
        assert st1["updated_at"] is not None

        # Execute semantic_search built-in tool
        res = await ctx.registry.execute(
            "semantic_search",
            {"query": "how does password login work?", "top_k": 2},
            str(ws),
        )
        first_line = res.splitlines()[0]
        assert "auth.md" in first_line
