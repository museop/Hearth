from __future__ import annotations

import json
from typing import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.schemas import ApprovalDecision, ChatRequest, FileCheckpointResponse, RegenerateRequest
from app.state import AppContext, get_ctx
from app.tools.local import revert_file_snapshot

router = APIRouter(prefix="/api", tags=["chat"])


def _sse_frame(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/sessions/{session_id}/chat")
async def stream_chat(
    session_id: str,
    payload: ChatRequest,
    ctx: AppContext = Depends(get_ctx),
) -> StreamingResponse:
    if ctx.db.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if ctx.agent.is_running(session_id):
        raise HTTPException(status_code=409, detail="Session already has an active generation running")

    if not payload.content.strip() and not payload.attachments:
        raise HTTPException(status_code=422, detail="Message content or attachment is required")

    async def event_generator() -> AsyncIterator[str]:
        async for event_name, data in ctx.agent.run_turn(
            session_id,
            payload.content,
            enable_thinking=payload.enable_thinking,
            attachments=payload.attachments,
        ):
            yield _sse_frame(event_name, data)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/sessions/{session_id}/regenerate")
async def regenerate_chat(
    session_id: str,
    payload: RegenerateRequest | None = None,
    ctx: AppContext = Depends(get_ctx),
) -> StreamingResponse:
    if ctx.db.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if ctx.agent.is_running(session_id):
        raise HTTPException(status_code=409, detail="Session already has an active generation running")

    enable_thinking = payload.enable_thinking if payload else True

    async def event_generator() -> AsyncIterator[str]:
        async for event_name, data in ctx.agent.regenerate_turn(
            session_id,
            enable_thinking=enable_thinking,
        ):
            yield _sse_frame(event_name, data)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/sessions/{session_id}/stop")
async def stop_chat(session_id: str, ctx: AppContext = Depends(get_ctx)) -> dict[str, bool]:
    stopped = ctx.agent.stop_session(session_id)
    return {"stopped": stopped}


@router.post("/approvals/{approval_id}")
async def resolve_approval(
    approval_id: str,
    decision: ApprovalDecision,
    ctx: AppContext = Depends(get_ctx),
) -> dict[str, bool]:
    resolved = ctx.approvals.resolve(approval_id, decision)
    if not resolved:
        raise HTTPException(status_code=404, detail="Pending approval not found or already resolved")
    return {"resolved": True}


@router.get("/sessions/{session_id}/checkpoints", response_model=list[FileCheckpointResponse])
def list_checkpoints(
    session_id: str,
    ctx: AppContext = Depends(get_ctx),
) -> list[FileCheckpointResponse]:
    if ctx.db.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return ctx.db.list_checkpoints(session_id)


@router.post("/checkpoints/{tool_call_id}/revert", response_model=FileCheckpointResponse)
def revert_checkpoint(
    tool_call_id: str,
    ctx: AppContext = Depends(get_ctx),
) -> FileCheckpointResponse:
    cp = ctx.db.get_checkpoint_raw(tool_call_id)
    if cp is None:
        raise HTTPException(status_code=404, detail="Checkpoint not found")
    settings = ctx.db.get_settings()
    try:
        revert_file_snapshot(
            file_path=cp["file_path"],
            existed=cp["existed"],
            original_content=cp["original_content"],
            workspace_dir=settings.workspace_dir,
            restrict_to_workspace=settings.restrict_to_workspace,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Failed to revert file: {exc}") from exc

    updated = ctx.db.mark_checkpoint_reverted(tool_call_id)
    assert updated is not None
    return updated
