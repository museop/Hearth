from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.llm.client import OpenAICompatClient
from app.schemas import Settings, SettingsUpdate, ToolInfo
from app.state import AppContext, get_ctx

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings", response_model=Settings)
def get_settings(ctx: AppContext = Depends(get_ctx)) -> Settings:
    return ctx.db.get_settings()


@router.put("/settings", response_model=Settings)
def update_settings(payload: SettingsUpdate, ctx: AppContext = Depends(get_ctx)) -> Settings:
    return ctx.db.update_settings(payload)


@router.get("/models")
async def list_models(
    base_url: str | None = Query(default=None),
    api_key: str | None = Query(default=None),
    ctx: AppContext = Depends(get_ctx),
) -> dict[str, list[str]]:
    settings = ctx.db.get_settings()
    client = OpenAICompatClient(
        base_url=base_url or settings.base_url,
        api_key=api_key or settings.api_key,
    )
    try:
        models = await client.list_models()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch models: {exc}") from exc
    return {"models": models}


@router.get("/tools", response_model=list[ToolInfo])
def list_tools(ctx: AppContext = Depends(get_ctx)) -> list[ToolInfo]:
    return ctx.registry.list_info()
