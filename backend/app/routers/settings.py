from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from app.llm.client import OpenAICompatClient
from app.schemas import (
    ActivateProfileRequest,
    PromptPresetCreate,
    PromptPresetResponse,
    PromptPresetUpdate,
    ProviderProfileCreate,
    ProviderProfileResponse,
    ProviderProfileUpdate,
    RagStatusResponse,
    Settings,
    SettingsUpdate,
    ToolInfo,
)
from app.security import is_masked_secret, mask_secret
from app.state import AppContext, get_ctx
from app.tools.local import load_workspace_instructions

router = APIRouter(prefix="/api", tags=["settings"])


def _mask_settings(s: Settings) -> Settings:
    return s.model_copy(
        update={
            "has_api_key": bool(s.api_key),
            "api_key": mask_secret(s.api_key),
        }
    )


def _mask_profile(p: ProviderProfileResponse) -> ProviderProfileResponse:
    return p.model_copy(
        update={
            "has_api_key": bool(p.api_key),
            "api_key": mask_secret(p.api_key),
        }
    )


@router.get("/settings", response_model=Settings)
def get_settings(ctx: AppContext = Depends(get_ctx)) -> Settings:
    return _mask_settings(ctx.db.get_settings())


@router.put("/settings", response_model=Settings)
def update_settings(payload: SettingsUpdate, ctx: AppContext = Depends(get_ctx)) -> Settings:
    if is_masked_secret(payload.api_key):
        payload = payload.model_copy(update={"api_key": None})
    return _mask_settings(ctx.db.update_settings(payload))


@router.get("/profiles", response_model=list[ProviderProfileResponse])
def list_profiles(ctx: AppContext = Depends(get_ctx)) -> list[ProviderProfileResponse]:
    return [_mask_profile(p) for p in ctx.db.list_profiles()]


@router.post("/profiles", response_model=ProviderProfileResponse, status_code=201)
def create_profile(
    payload: ProviderProfileCreate,
    ctx: AppContext = Depends(get_ctx),
) -> ProviderProfileResponse:
    if is_masked_secret(payload.api_key):
        payload = payload.model_copy(update={"api_key": ctx.db.get_settings().api_key})
    try:
        return _mask_profile(ctx.db.create_profile(payload))
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Provider profile '{payload.name}' already exists",
        ) from exc


@router.put("/profiles/{profile_id}", response_model=ProviderProfileResponse)
def update_profile(
    profile_id: str,
    payload: ProviderProfileUpdate,
    ctx: AppContext = Depends(get_ctx),
) -> ProviderProfileResponse:
    if is_masked_secret(payload.api_key):
        payload = payload.model_copy(update={"api_key": None})
    try:
        updated = ctx.db.update_profile(profile_id, payload)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Profile name already exists") from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")
    return _mask_profile(updated)


@router.delete("/profiles/{profile_id}", status_code=204)
def delete_profile(profile_id: str, ctx: AppContext = Depends(get_ctx)) -> None:
    if not ctx.db.delete_profile(profile_id):
        raise HTTPException(status_code=404, detail="Provider profile not found")


@router.post("/profiles/{profile_id}/activate", response_model=Settings)
def activate_profile(
    profile_id: str,
    payload: ActivateProfileRequest | None = None,
    ctx: AppContext = Depends(get_ctx),
) -> Settings:
    updated = ctx.db.activate_profile(
        profile_id,
        model_override=payload.model if payload else None,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")
    return _mask_settings(updated)


@router.get("/models")
async def list_models(
    base_url: str | None = Query(default=None),
    api_key: str | None = Query(default=None),
    ctx: AppContext = Depends(get_ctx),
) -> dict[str, list[str]]:
    settings = ctx.db.get_settings()
    effective_key = settings.api_key if (not api_key or is_masked_secret(api_key)) else api_key
    client = OpenAICompatClient(
        base_url=base_url or settings.base_url,
        api_key=effective_key,
    )
    try:
        models = await client.list_models()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch models: {exc}") from exc
    return {"models": models}


@router.get("/tools", response_model=list[ToolInfo])
def list_tools(ctx: AppContext = Depends(get_ctx)) -> list[ToolInfo]:
    disabled = set(ctx.db.get_settings().disabled_tools)
    return ctx.registry.list_info(disabled_tools=disabled)


@router.get("/workspace/instructions")
def get_workspace_instructions(ctx: AppContext = Depends(get_ctx)) -> dict[str, object]:
    settings = ctx.db.get_settings()
    if not settings.load_workspace_instructions:
        return {"filename": None, "chars": 0, "enabled": False}
    fname, text = load_workspace_instructions(settings.workspace_dir)
    return {"filename": fname, "chars": len(text), "enabled": True}


@router.get("/rag/status", response_model=RagStatusResponse)
def get_rag_status(ctx: AppContext = Depends(get_ctx)) -> RagStatusResponse:
    return ctx.rag.get_status()


@router.post("/rag/index", response_model=RagStatusResponse)
async def index_rag_workspace(ctx: AppContext = Depends(get_ctx)) -> RagStatusResponse:
    try:
        return await ctx.rag.index_workspace()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to index workspace: {exc}") from exc


@router.get("/presets", response_model=list[PromptPresetResponse])
def list_presets(ctx: AppContext = Depends(get_ctx)) -> list[PromptPresetResponse]:
    return ctx.db.list_presets()


@router.post("/presets", response_model=PromptPresetResponse, status_code=201)
def create_preset(
    payload: PromptPresetCreate,
    ctx: AppContext = Depends(get_ctx),
) -> PromptPresetResponse:
    try:
        return ctx.db.create_preset(payload)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Preset command '/{payload.command}' already exists",
        ) from exc


@router.put("/presets/{preset_id}", response_model=PromptPresetResponse)
def update_preset(
    preset_id: str,
    payload: PromptPresetUpdate,
    ctx: AppContext = Depends(get_ctx),
) -> PromptPresetResponse:
    try:
        updated = ctx.db.update_preset(preset_id, payload)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Preset command already exists") from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Preset not found")
    return updated


@router.delete("/presets/{preset_id}", status_code=204)
def delete_preset(preset_id: str, ctx: AppContext = Depends(get_ctx)) -> None:
    if not ctx.db.delete_preset(preset_id):
        raise HTTPException(status_code=404, detail="Preset not found")
