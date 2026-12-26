from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agent.loop import ClientFactory
from app.routers import chat, mcp, ollama, sessions, settings
from app.state import build_context


def create_app(
    db_path: Path | None = None,
    client_factory: ClientFactory | None = None,
) -> FastAPI:
    ctx = build_context(db_path=db_path, client_factory=client_factory)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await ctx.mcp.startup()
        try:
            yield
        finally:
            await ctx.mcp.shutdown()

    app = FastAPI(title="hearth", version="0.1.0", lifespan=lifespan)
    app.state.ctx = ctx

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(sessions.router)
    app.include_router(chat.router)
    app.include_router(settings.router)
    app.include_router(mcp.router)
    app.include_router(ollama.router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
