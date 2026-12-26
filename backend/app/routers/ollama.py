from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, HTTPException

from app.schemas import (
    OllamaPreloadRequest,
    OllamaRunningModel,
    OllamaStatusResponse,
    OllamaUnloadRequest,
)
from app.state import AppContext, get_ctx

router = APIRouter(prefix="/api/ollama", tags=["ollama"])


def _ollama_origin(base_url: str) -> str:
    cleaned = base_url.strip().rstrip("/")
    if cleaned.endswith("/v1"):
        cleaned = cleaned[:-3]
    return cleaned.rstrip("/")


@router.get("/ps", response_model=OllamaStatusResponse)
async def ollama_ps(ctx: AppContext = Depends(get_ctx)) -> OllamaStatusResponse:
    settings = ctx.db.get_settings()
    origin = _ollama_origin(settings.base_url)
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{origin}/api/ps")
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        return OllamaStatusResponse(
            available=False,
            origin=origin,
            models=[],
            error=str(exc),
        )

    models: list[OllamaRunningModel] = []
    for item in data.get("models", []):
        models.append(
            OllamaRunningModel(
                name=str(item.get("name") or item.get("model") or ""),
                size=int(item.get("size") or 0),
                size_vram=int(item.get("size_vram") or 0),
                expires_at=str(item.get("expires_at") or ""),
            )
        )
    return OllamaStatusResponse(available=True, origin=origin, models=models)


@router.post("/unload")
async def ollama_unload(
    payload: OllamaUnloadRequest,
    ctx: AppContext = Depends(get_ctx),
) -> dict[str, object]:
    origin = _ollama_origin(ctx.db.get_settings().base_url)
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{origin}/api/generate",
                json={"model": payload.model, "keep_alive": 0},
            )
            resp.raise_for_status()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to unload model: {exc}") from exc
    return {"unloaded": True, "model": payload.model}


@router.post("/preload")
async def ollama_preload(
    payload: OllamaPreloadRequest,
    ctx: AppContext = Depends(get_ctx),
) -> dict[str, object]:
    origin = _ollama_origin(ctx.db.get_settings().base_url)
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                f"{origin}/api/generate",
                json={"model": payload.model, "keep_alive": payload.keep_alive},
            )
            resp.raise_for_status()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to preload model: {exc}") from exc
    return {"loaded": True, "model": payload.model, "keep_alive": payload.keep_alive}
