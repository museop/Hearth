from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.schemas import (
    McpPromptRenderRequest,
    McpPromptSummary,
    McpResourceReadRequest,
    McpResourceSummary,
    McpServerCreate,
    McpServerResponse,
    McpServerUpdate,
)
from app.security import mask_secret_map, merge_secret_map
from app.state import AppContext, get_ctx

router = APIRouter(prefix="/api/mcp", tags=["mcp"])


def _mask_server(srv: McpServerResponse) -> McpServerResponse:
    return srv.model_copy(
        update={
            "env": mask_secret_map(srv.env),
            "headers": mask_secret_map(srv.headers),
        }
    )


@router.get("/servers", response_model=list[McpServerResponse])
def list_servers(ctx: AppContext = Depends(get_ctx)) -> list[McpServerResponse]:
    return [_mask_server(s) for s in ctx.mcp.list_server_statuses()]


@router.post("/servers", response_model=McpServerResponse, status_code=201)
async def add_server(
    payload: McpServerCreate,
    ctx: AppContext = Depends(get_ctx),
) -> McpServerResponse:
    try:
        created = ctx.db.add_mcp_server(payload)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail=f"MCP server '{payload.name}' already exists") from exc

    if payload.enabled:
        await ctx.mcp.connect_server(created["id"])

    for srv in ctx.mcp.list_server_statuses():
        if srv.id == created["id"]:
            return _mask_server(srv)
    raise HTTPException(status_code=500, detail="Server created but status unavailable")


@router.put("/servers/{server_id}", response_model=McpServerResponse)
async def update_server(
    server_id: str,
    payload: McpServerUpdate,
    ctx: AppContext = Depends(get_ctx),
) -> McpServerResponse:
    existing = ctx.db.get_mcp_server(server_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="MCP server not found")

    if payload.env is not None:
        payload = payload.model_copy(
            update={"env": merge_secret_map(payload.env, existing["env"])}
        )
    if payload.headers is not None:
        payload = payload.model_copy(
            update={"headers": merge_secret_map(payload.headers, existing["headers"])}
        )

    try:
        updated = ctx.db.update_mcp_server(server_id, payload)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="MCP server name already exists") from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="MCP server not found")

    if updated["enabled"]:
        await ctx.mcp.connect_server(server_id)
    else:
        await ctx.mcp.disconnect_server(server_id)

    for srv in ctx.mcp.list_server_statuses():
        if srv.id == server_id:
            return _mask_server(srv)
    raise HTTPException(status_code=404, detail="MCP server not found")


@router.delete("/servers/{server_id}", status_code=204)
async def delete_server(server_id: str, ctx: AppContext = Depends(get_ctx)) -> None:
    await ctx.mcp.disconnect_server(server_id)
    if not ctx.db.delete_mcp_server(server_id):
        raise HTTPException(status_code=404, detail="MCP server not found")


@router.post("/servers/{server_id}/reconnect", response_model=McpServerResponse)
async def reconnect_server(
    server_id: str,
    ctx: AppContext = Depends(get_ctx),
) -> McpServerResponse:
    if ctx.db.get_mcp_server(server_id) is None:
        raise HTTPException(status_code=404, detail="MCP server not found")
    await ctx.mcp.connect_server(server_id)
    for srv in ctx.mcp.list_server_statuses():
        if srv.id == server_id:
            return _mask_server(srv)
    raise HTTPException(status_code=404, detail="MCP server not found")


@router.get("/prompts", response_model=list[McpPromptSummary])
def list_prompts(ctx: AppContext = Depends(get_ctx)) -> list[McpPromptSummary]:
    return ctx.mcp.list_all_prompts()


@router.post("/servers/{server_id}/prompts/{prompt_name}")
async def render_prompt(
    server_id: str,
    prompt_name: str,
    payload: McpPromptRenderRequest | None = None,
    ctx: AppContext = Depends(get_ctx),
) -> dict[str, str]:
    try:
        text = await ctx.mcp.get_prompt(
            server_id,
            prompt_name,
            arguments=payload.arguments if payload else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to get prompt: {exc}") from exc
    return {"text": text}


@router.get("/resources", response_model=list[McpResourceSummary])
def list_resources(ctx: AppContext = Depends(get_ctx)) -> list[McpResourceSummary]:
    return ctx.mcp.list_all_resources()


@router.post("/servers/{server_id}/resources/read")
async def read_resource(
    server_id: str,
    payload: McpResourceReadRequest,
    ctx: AppContext = Depends(get_ctx),
) -> dict[str, str]:
    try:
        content = await ctx.mcp.read_resource(server_id, payload.uri)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to read resource: {exc}") from exc
    return {"uri": payload.uri, "content": content}
