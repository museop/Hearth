from __future__ import annotations

import asyncio
import uuid

from app.schemas import ApprovalDecision


class ApprovalManager:
    def __init__(self) -> None:
        self._pending: dict[str, asyncio.Future[ApprovalDecision]] = {}
        self._by_session: dict[str, set[str]] = {}
        self._session_allowed: dict[str, set[str]] = {}

    def allow_tool_for_session(self, session_id: str, tool_name: str) -> None:
        self._session_allowed.setdefault(session_id, set()).add(tool_name)

    def is_tool_allowed_for_session(self, session_id: str, tool_name: str) -> bool:
        return tool_name in self._session_allowed.get(session_id, set())

    def clear_session_allowed(self, session_id: str) -> None:
        self._session_allowed.pop(session_id, None)

    def create(self, session_id: str) -> tuple[str, asyncio.Future[ApprovalDecision]]:
        loop = asyncio.get_running_loop()
        approval_id = str(uuid.uuid4())
        future: asyncio.Future[ApprovalDecision] = loop.create_future()
        self._pending[approval_id] = future
        self._by_session.setdefault(session_id, set()).add(approval_id)
        return approval_id, future

    def resolve(self, approval_id: str, decision: ApprovalDecision) -> bool:
        future = self._pending.pop(approval_id, None)
        if future is None:
            return False
        for ids in self._by_session.values():
            ids.discard(approval_id)
        if not future.done():
            future.set_result(decision)
        return True

    def cancel_session(self, session_id: str) -> None:
        ids = self._by_session.pop(session_id, set())
        for approval_id in ids:
            future = self._pending.pop(approval_id, None)
            if future and not future.done():
                future.set_result(ApprovalDecision(approved=False, reason="Generation cancelled by user."))

    def cleanup(self, session_id: str, approval_id: str) -> None:
        self._pending.pop(approval_id, None)
        ids = self._by_session.get(session_id)
        if ids is not None:
            ids.discard(approval_id)
