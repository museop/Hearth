from __future__ import annotations

import json
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from app.schemas import (
    CompactRequest,
    CompactResponse,
    MessageResponse,
    SessionCreate,
    SessionPendingResponse,
    SessionResponse,
    SessionUpdate,
    TruncateMessagesRequest,
)
from app.state import AppContext, get_ctx

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.get("", response_model=list[SessionResponse])
def list_sessions(
    q: str | None = Query(default=None),
    ctx: AppContext = Depends(get_ctx),
) -> list[SessionResponse]:
    return ctx.db.list_sessions(query=q)


@router.post("", response_model=SessionResponse, status_code=201)
def create_session(payload: SessionCreate, ctx: AppContext = Depends(get_ctx)) -> SessionResponse:
    return ctx.db.create_session(title=payload.title)


@router.patch("/{session_id}", response_model=SessionResponse)
def rename_session(
    session_id: str,
    payload: SessionUpdate,
    ctx: AppContext = Depends(get_ctx),
) -> SessionResponse:
    updated = ctx.db.update_session(
        session_id,
        title=payload.title,
        system_prompt=payload.system_prompt,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return updated


@router.delete("/{session_id}", status_code=204)
def delete_session(session_id: str, ctx: AppContext = Depends(get_ctx)) -> None:
    ctx.agent.stop_session(session_id)
    ctx.approvals.clear_session_allowed(session_id)
    if not ctx.db.delete_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found")


@router.get("/{session_id}/messages", response_model=list[MessageResponse])
def get_messages(session_id: str, ctx: AppContext = Depends(get_ctx)) -> list[MessageResponse]:
    if ctx.db.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return ctx.db.list_messages(session_id)


@router.get("/{session_id}/pending", response_model=SessionPendingResponse)
def get_session_pending(
    session_id: str,
    ctx: AppContext = Depends(get_ctx),
) -> SessionPendingResponse:
    if ctx.db.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionPendingResponse(
        running=ctx.agent.is_running(session_id),
        pending_approvals=ctx.approvals.list_pending(session_id),
    )


@router.post("/{session_id}/truncate", response_model=list[MessageResponse])
def truncate_messages(
    session_id: str,
    payload: TruncateMessagesRequest,
    ctx: AppContext = Depends(get_ctx),
) -> list[MessageResponse]:
    if ctx.db.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="Session not found")
    deleted = ctx.db.delete_messages_from(
        session_id=session_id,
        message_id=payload.message_id,
        inclusive=payload.inclusive,
    )
    if deleted < 0:
        raise HTTPException(status_code=404, detail="Message not found in session")
    return ctx.db.list_messages(session_id)


@router.get("/{session_id}/export")
def export_session(
    session_id: str,
    format: Literal["markdown", "json"] = Query(default="markdown"),
    ctx: AppContext = Depends(get_ctx),
) -> Response:
    session = ctx.db.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    messages = ctx.db.list_messages(session_id)
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", session.title).strip("-") or session.id[:8]

    if format == "json":
        payload = {
            "session": session.model_dump(),
            "messages": [m.model_dump() for m in messages],
        }
        return Response(
            content=json.dumps(payload, ensure_ascii=False, indent=2),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{slug}.json"'},
        )

    lines: list[str] = [f"# {session.title}", "", f"- Session ID: `{session.id}`", f"- Created: {session.created_at}", ""]
    for m in messages:
        if m.role == "user":
            lines.extend(["## User", "", m.content, ""])
        elif m.role == "assistant":
            lines.append("## Assistant")
            lines.append("")
            if m.thinking:
                lines.extend(["<details>", "<summary>Thinking</summary>", "", m.thinking, "", "</details>", ""])
            if m.content:
                lines.extend([m.content, ""])
            for tc in m.tool_calls:
                args_str = (
                    json.dumps(tc.arguments, ensure_ascii=False, indent=2)
                    if isinstance(tc.arguments, dict)
                    else str(tc.arguments)
                )
                lines.extend([f"### Tool Call: `{tc.name}`", "", "```json", args_str, "```", ""])
        elif m.role == "tool":
            lines.extend([f"### Tool Result: `{m.tool_name or 'tool'}` ({m.status})", "", "```text", m.content, "```", ""])
        elif m.role == "system" and m.status == "compacted":
            lines.extend(["## Earlier Conversation Summary", "", m.content, ""])

    return Response(
        content="\n".join(lines),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{slug}.md"'},
    )


@router.post("/{session_id}/compact", response_model=CompactResponse)
async def compact_session(
    session_id: str,
    payload: CompactRequest | None = None,
    ctx: AppContext = Depends(get_ctx),
) -> CompactResponse:
    if ctx.db.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="Session not found")
    keep_recent = payload.keep_recent if payload else 4
    try:
        return await ctx.agent.compact_session(session_id, keep_recent=keep_recent)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to compact session: {exc}") from exc
