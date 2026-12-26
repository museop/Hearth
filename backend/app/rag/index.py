from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Any, Callable

from app.db import Database
from app.llm.client import OpenAICompatClient
from app.schemas import RagStatusResponse, Settings

ClientFactory = Callable[[Settings], OpenAICompatClient]

INDEXABLE_EXTS = {
    ".md",
    ".txt",
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".json",
    ".yml",
    ".yaml",
    ".toml",
    ".sh",
    ".css",
    ".html",
    ".go",
    ".rs",
    ".sql",
}
IGNORED_DIRS = {".git", "node_modules", ".venv", "__pycache__", "dist", "data", ".pytest_cache", ".vitepress"}
MAX_FILE_BYTES = 200_000
CHUNK_SIZE = 900
CHUNK_OVERLAP = 150
MAX_CHUNKS = 400


def _default_client_factory(settings: Settings) -> OpenAICompatClient:
    return OpenAICompatClient(base_url=settings.base_url, api_key=settings.api_key)


def _chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    chunks: list[str] = []
    start = 0
    step = max(1, size - overlap)
    while start < len(cleaned):
        piece = cleaned[start : start + size].strip()
        if piece:
            chunks.append(piece)
        if start + size >= len(cleaned):
            break
        start += step
    return chunks


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class RagService:
    def __init__(self, db: Database, client_factory: ClientFactory | None = None) -> None:
        self.db = db
        self._client_factory = client_factory or _default_client_factory

    def _normalized_workspace(self, workspace_dir: str | None = None) -> str:
        raw = workspace_dir or self.db.get_settings().workspace_dir
        return str(Path(raw).expanduser().resolve())

    def get_status(self, workspace_dir: str | None = None) -> RagStatusResponse:
        settings = self.db.get_settings()
        ws = self._normalized_workspace(workspace_dir)
        files, chunks, updated_at = self.db.get_rag_stats(ws)
        return RagStatusResponse(
            workspace_dir=ws,
            embedding_model=settings.embedding_model,
            file_count=files,
            chunk_count=chunks,
            updated_at=updated_at,
        )

    async def index_workspace(self, workspace_dir: str | None = None) -> RagStatusResponse:
        settings = self.db.get_settings()
        ws = self._normalized_workspace(workspace_dir)
        root = Path(ws)
        if not root.exists() or not root.is_dir():
            raise ValueError(f"Workspace directory not found: {ws}")

        raw_chunks: list[dict[str, Any]] = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
            for fname in sorted(filenames):
                fpath = Path(dirpath) / fname
                if fpath.suffix.lower() not in INDEXABLE_EXTS:
                    continue
                try:
                    if fpath.stat().st_size > MAX_FILE_BYTES:
                        continue
                    text = fpath.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                rel = str(fpath.relative_to(root))
                for idx, chunk in enumerate(_chunk_text(text)):
                    raw_chunks.append({"file_path": rel, "chunk_index": idx, "content": chunk})
                    if len(raw_chunks) >= MAX_CHUNKS:
                        break
                if len(raw_chunks) >= MAX_CHUNKS:
                    break
            if len(raw_chunks) >= MAX_CHUNKS:
                break

        client = self._client_factory(settings)
        indexed: list[dict[str, Any]] = []
        batch_size = 32
        for i in range(0, len(raw_chunks), batch_size):
            batch = raw_chunks[i : i + batch_size]
            vectors = await client.embed_texts(
                [item["content"] for item in batch],
                model=settings.embedding_model,
            )
            for item, vec in zip(batch, vectors):
                indexed.append({**item, "vector": vec})

        self.db.replace_rag_chunks(ws, indexed)
        return self.get_status(ws)

    async def search(self, query: str, top_k: int = 5, workspace_dir: str | None = None) -> str:
        q = query.strip()
        if not q:
            return "Error: 'query' is required."
        k = max(1, min(int(top_k or 5), 15))
        settings = self.db.get_settings()
        ws = self._normalized_workspace(workspace_dir)
        stored = self.db.list_rag_chunks(ws)
        if not stored:
            return (
                "No semantic index exists for the current workspace yet. "
                "Ask the user to index the workspace in Settings (RAG) or use search_files."
            )

        client = self._client_factory(settings)
        q_vecs = await client.embed_texts([q], model=settings.embedding_model)
        if not q_vecs:
            return "Error: Embedding model returned empty vector."
        q_vec = q_vecs[0]

        scored = [
            (_cosine_similarity(q_vec, item["vector"]), item)
            for item in stored
        ]
        scored.sort(key=lambda pair: pair[0], reverse=True)
        top = scored[:k]

        lines: list[str] = []
        for rank, (score, item) in enumerate(top, start=1):
            lines.append(
                f"{rank}. {item['file_path']} (chunk #{item['chunk_index']}, score={score:.3f})\n"
                f"{item['content']}"
            )
        return "\n\n---\n\n".join(lines)
