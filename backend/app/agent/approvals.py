from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from typing import Any

from app.schemas import ApprovalDecision, PendingApprovalResponse


@dataclass
class _PendingEntry:
    approval_id: str
    session_id: str
    tool_call_id: str
    tool_name: str
    arguments: dict[str, Any]
    diff_preview: str | None
    future: asyncio.Future[ApprovalDecision]


class ApprovalManager:
    def __init__(self) -> None:
        self._pending: dict[str, _PendingEntry] = {}
        self._by_session: dict[str, set[str]] = {}
        self._session_allowed: dict[str, set[str]] = {}

    def allow_tool_for_session(self, session_id: str, tool_name: str) -> None:
        self._session_allowed.setdefault(session_id, set()).add(tool_name)

    def is_tool_allowed_for_session(self, session_id: str, tool_name: str) -> bool:
        return tool_name in self._session_allowed.get(session_id, set())

    def clear_session_allowed(self, session_id: str) -> None:
        self._session_allowed.pop(session_id, None)

    def create(
        self,
        session_id: str,
        tool_call_id: str = "",
        tool_name: str = "",
        arguments: dict[str, Any] | None = None,
        diff_preview: str | None = None,
    ) -> tuple[str, asyncio.Future[ApprovalDecision]]:
        loop = asyncio.get_running_loop()
        approval_id = str(uuid.uuid4())
        future: asyncio.Future[ApprovalDecision] = loop.create_future()
        self._pending[approval_id] = _PendingEntry(
            approval_id=approval_id,
            session_id=session_id,
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            arguments=arguments or {},
            diff_preview=diff_preview,
            future=future,
        )
        self._by_session.setdefault(session_id, set()).add(approval_id)
        return approval_id, future

    def list_pending(self, session_id: str) -> list[PendingApprovalResponse]:
        ids = self._by_session.get(session_id, set())
        out: list[PendingApprovalResponse] = []
        for approval_id in ids:
            entry = self._pending.get(approval_id)
            if entry and not entry.future.done():
                out.append(
                    PendingApprovalResponse(
                        approval_id=entry.approval_id,
                        tool_call_id=entry.tool_call_id,
                        tool_name=entry.tool_name,
                        arguments=entry.arguments,
                        diff_preview=entry.diff_preview,
                    )
                )
        return out

    def resolve(self, approval_id: str, decision: ApprovalDecision) -> bool:
        entry = self._pending.pop(approval_id, None)
        if entry is None:
            return False
        ids = self._by_session.get(entry.session_id)
        if ids is not None:
            ids.discard(approval_id)
        if not entry.future.done():
            entry.future.set_result(decision)
        return True

    def cancel_session(self, session_id: str) -> None:
        ids = self._by_session.pop(session_id, set())
        for approval_id in ids:
            entry = self._pending.pop(approval_id, None)
            if entry and not entry.future.done():
                entry.future.set_result(
                    ApprovalDecision(approved=False, reason="Generation cancelled by user.")
                )

    def cleanup(self, session_id: str, approval_id: str) -> None:
        self._pending.pop(approval_id, None)
        ids = self._by_session.get(session_id)
        if ids is not None:
            ids.discard(approval_id)
