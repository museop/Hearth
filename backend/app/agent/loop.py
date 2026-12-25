from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator, Callable

from app.agent.approvals import ApprovalManager
from app.db import Database
from app.llm.client import OpenAICompatClient
from app.schemas import ApprovalDecision, MessageResponse, Settings
from app.tools.registry import ToolRegistry

ClientFactory = Callable[[Settings], OpenAICompatClient]


def _default_client_factory(settings: Settings) -> OpenAICompatClient:
    return OpenAICompatClient(base_url=settings.base_url, api_key=settings.api_key)


def _format_openai_messages(
    history: list[MessageResponse],
    settings: Settings,
) -> list[dict[str, Any]]:
    system_text = (settings.system_prompt or "").strip()
    if settings.workspace_dir:
        ws_note = f"\n\nCurrent local workspace directory: {settings.workspace_dir}"
        system_text = (system_text + ws_note).strip()

    msgs: list[dict[str, Any]] = []
    if system_text:
        msgs.append({"role": "system", "content": system_text})

    for m in history:
        if m.role == "user":
            msgs.append({"role": "user", "content": m.content})
        elif m.role == "assistant":
            entry: dict[str, Any] = {"role": "assistant", "content": m.content or ""}
            if m.tool_calls:
                entry["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": (
                                json.dumps(tc.arguments, ensure_ascii=False)
                                if isinstance(tc.arguments, dict)
                                else str(tc.arguments)
                            ),
                        },
                    }
                    for tc in m.tool_calls
                ]
            msgs.append(entry)
        elif m.role == "tool":
            msgs.append(
                {
                    "role": "tool",
                    "tool_call_id": m.tool_call_id or "",
                    "content": m.content,
                }
            )
    return msgs


class AgentRunner:
    def __init__(
        self,
        db: Database,
        registry: ToolRegistry,
        approvals: ApprovalManager,
        client_factory: ClientFactory | None = None,
    ) -> None:
        self.db = db
        self.registry = registry
        self.approvals = approvals
        self._client_factory = client_factory or _default_client_factory
        self._cancel_events: dict[str, asyncio.Event] = {}

    def stop_session(self, session_id: str) -> bool:
        ev = self._cancel_events.get(session_id)
        self.approvals.cancel_session(session_id)
        if ev is not None:
            ev.set()
            return True
        return False

    async def run_turn(
        self,
        session_id: str,
        user_content: str,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        cancel_event = asyncio.Event()
        self._cancel_events[session_id] = cancel_event

        try:
            session = self.db.get_session(session_id)
            if session is None:
                yield ("error", {"message": "Session not found."})
                return

            settings = self.db.get_settings()
            existing_messages = self.db.list_messages(session_id)

            user_msg = self.db.add_message(session_id=session_id, role="user", content=user_content)
            yield ("user_message", {"message": user_msg.model_dump()})

            # Auto-title new sessions from the first user prompt
            if not existing_messages and session.title in ("새 대화", "New Chat", ""):
                short_title = " ".join(user_content.strip().split())[:42]
                if len(user_content.strip()) > 42:
                    short_title += "…"
                updated = self.db.update_session(session_id, short_title or "새 대화")
                if updated:
                    yield ("session_updated", {"session": updated.model_dump()})

            client = self._client_factory(settings)
            openai_tools = self.registry.to_openai_tools()

            for step in range(1, settings.max_steps + 1):
                if cancel_event.is_set():
                    yield ("done", {"cancelled": True})
                    return

                history = self.db.list_messages(session_id)
                openai_messages = _format_openai_messages(history, settings)

                yield ("assistant_start", {"step": step})

                content_parts: list[str] = []
                thinking_parts: list[str] = []
                tool_calls_out: list[dict[str, Any]] = []

                async for ev in client.stream_chat(
                    messages=openai_messages,
                    model=settings.model,
                    tools=openai_tools if openai_tools else None,
                    temperature=settings.temperature,
                ):
                    if cancel_event.is_set():
                        break
                    if ev.kind == "thinking":
                        thinking_parts.append(ev.text)
                        yield ("thinking_delta", {"delta": ev.text})
                    elif ev.kind == "content":
                        content_parts.append(ev.text)
                        yield ("content_delta", {"delta": ev.text})
                    elif ev.kind == "done":
                        for tc in ev.tool_calls:
                            tool_calls_out.append(
                                {
                                    "id": tc.id,
                                    "name": tc.name,
                                    "arguments": tc.parsed_arguments(),
                                }
                            )

                full_content = "".join(content_parts)
                full_thinking = "".join(thinking_parts)

                if cancel_event.is_set():
                    if full_content or full_thinking:
                        partial_msg = self.db.add_message(
                            session_id=session_id,
                            role="assistant",
                            content=full_content,
                            thinking=full_thinking,
                            status="cancelled",
                        )
                        yield ("assistant_done", {"message": partial_msg.model_dump()})
                    yield ("done", {"cancelled": True})
                    return

                assistant_msg = self.db.add_message(
                    session_id=session_id,
                    role="assistant",
                    content=full_content,
                    thinking=full_thinking,
                    tool_calls=tool_calls_out,
                    status="done",
                )
                yield ("assistant_done", {"message": assistant_msg.model_dump()})

                if not tool_calls_out:
                    yield ("done", {"cancelled": False})
                    return

                # Execute requested tools (with HITL approval where required)
                for tc in tool_calls_out:
                    if cancel_event.is_set():
                        yield ("done", {"cancelled": True})
                        return

                    tc_id = tc["id"]
                    tc_name = tc["name"]
                    tc_args = tc["arguments"] if isinstance(tc["arguments"], dict) else {}

                    if self.registry.requires_approval(tc_name, settings.approval_mode):
                        approval_id, future = self.approvals.create(session_id)
                        yield (
                            "approval_required",
                            {
                                "approval_id": approval_id,
                                "tool_call_id": tc_id,
                                "tool_name": tc_name,
                                "arguments": tc_args,
                            },
                        )
                        try:
                            decision: ApprovalDecision = await future
                        finally:
                            self.approvals.cleanup(session_id, approval_id)

                        yield (
                            "approval_resolved",
                            {
                                "approval_id": approval_id,
                                "tool_call_id": tc_id,
                                "approved": decision.approved,
                                "reason": decision.reason,
                            },
                        )

                        if not decision.approved:
                            reject_text = "Tool execution was rejected by the user."
                            if decision.reason:
                                reject_text += f" Reason: {decision.reason}"
                            tool_msg = self.db.add_message(
                                session_id=session_id,
                                role="tool",
                                content=reject_text,
                                tool_call_id=tc_id,
                                tool_name=tc_name,
                                status="rejected",
                            )
                            yield ("tool_result", {"message": tool_msg.model_dump()})
                            continue

                    yield (
                        "tool_start",
                        {
                            "tool_call_id": tc_id,
                            "tool_name": tc_name,
                            "arguments": tc_args,
                        },
                    )

                    result_text = await self.registry.execute(tc_name, tc_args, settings.workspace_dir)
                    status = "error" if result_text.startswith("Error:") else "done"
                    tool_msg = self.db.add_message(
                        session_id=session_id,
                        role="tool",
                        content=result_text,
                        tool_call_id=tc_id,
                        tool_name=tc_name,
                        status=status,
                    )
                    yield ("tool_result", {"message": tool_msg.model_dump()})

            yield ("error", {"message": f"Reached max agent steps ({settings.max_steps})."})
        except Exception as exc:
            yield ("error", {"message": str(exc)})
        finally:
            self._cancel_events.pop(session_id, None)
            self.approvals.cancel_session(session_id)
