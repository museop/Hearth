from __future__ import annotations

import asyncio
import inspect
import json
from typing import Any, AsyncIterator, Callable

from app.agent.approvals import ApprovalManager
from app.db import Database
from app.llm.client import OpenAICompatClient
from app.schemas import ApprovalDecision, AttachmentData, CompactResponse, MessageResponse, Settings
from app.tools.local import capture_file_snapshot, load_workspace_instructions, preview_file_diff
from app.tools.registry import ToolRegistry

ClientFactory = Callable[[Settings], OpenAICompatClient]


def _default_client_factory(settings: Settings) -> OpenAICompatClient:
    return OpenAICompatClient(base_url=settings.base_url, api_key=settings.api_key)


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    total_chars = 0
    for m in messages:
        total_chars += len(str(m.get("content") or ""))
        if m.get("tool_calls"):
            total_chars += len(json.dumps(m["tool_calls"], ensure_ascii=False))
    return max(1, total_chars // 3)


def _format_openai_messages(
    history: list[MessageResponse],
    settings: Settings,
    enable_thinking: bool = True,
    session_system_prompt: str = "",
) -> list[dict[str, Any]]:
    base_prompt = session_system_prompt.strip() or (settings.system_prompt or "").strip()
    system_text = base_prompt
    if settings.workspace_dir:
        ws_note = f"\n\nCurrent local workspace directory: {settings.workspace_dir}"
        system_text = (system_text + ws_note).strip()
        if settings.load_workspace_instructions:
            inst_name, inst_text = load_workspace_instructions(settings.workspace_dir)
            if inst_name and inst_text:
                system_text = (
                    f"{system_text}\n\nProject instructions ({inst_name}):\n{inst_text}"
                ).strip()
    if not enable_thinking and "qwen3" in (settings.model or "").lower():
        system_text = (system_text + "\n/no_think").strip()

    msgs: list[dict[str, Any]] = []
    if system_text:
        msgs.append({"role": "system", "content": system_text})

    for m in history:
        if m.role == "system" and m.status == "compacted":
            msgs.append(
                {
                    "role": "system",
                    "content": f"Summary of earlier conversation:\n{m.content}",
                }
            )
        elif m.role == "user":
            if not m.attachments:
                msgs.append({"role": "user", "content": m.content})
            else:
                text_parts: list[str] = []
                if m.content:
                    text_parts.append(m.content)
                image_parts: list[dict[str, Any]] = []
                for att in m.attachments:
                    if att.kind == "text":
                        body = att.content[:24000]
                        text_parts.append(f'<attached_file name="{att.name}">\n{body}\n</attached_file>')
                    elif att.kind == "image" and att.content.startswith("data:image/"):
                        image_parts.append({"type": "image_url", "image_url": {"url": att.content}})

                combined_text = "\n\n".join(text_parts)
                if image_parts:
                    content_blocks: list[dict[str, Any]] = []
                    if combined_text:
                        content_blocks.append({"type": "text", "text": combined_text})
                    content_blocks.extend(image_parts)
                    msgs.append({"role": "user", "content": content_blocks})
                else:
                    msgs.append({"role": "user", "content": combined_text})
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
        self._session_locks: dict[str, asyncio.Lock] = {}

    def _get_lock(self, session_id: str) -> asyncio.Lock:
        lock = self._session_locks.get(session_id)
        if lock is None:
            lock = asyncio.Lock()
            self._session_locks[session_id] = lock
        return lock

    def is_running(self, session_id: str) -> bool:
        lock = self._session_locks.get(session_id)
        return bool(lock and lock.locked())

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
        enable_thinking: bool = True,
        attachments: list[AttachmentData] | None = None,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        lock = self._get_lock(session_id)
        if lock.locked():
            yield ("error", {"message": "Session already has an active generation running."})
            return

        async with lock:
            session = self.db.get_session(session_id)
            if session is None:
                yield ("error", {"message": "Session not found."})
                return

            existing_messages = self.db.list_messages(session_id)
            att_dicts = [a.model_dump() for a in (attachments or [])]
            user_msg = self.db.add_message(
                session_id=session_id,
                role="user",
                content=user_content,
                attachments=att_dicts,
            )
            yield ("user_message", {"message": user_msg.model_dump()})

            # Auto-title new sessions from the first user prompt
            if not existing_messages and session.title in ("새 대화", "New Chat", ""):
                seed_text = user_content.strip() or (attachments[0].name if attachments else "")
                short_title = " ".join(seed_text.split())[:42]
                if len(seed_text) > 42:
                    short_title += "…"
                updated = self.db.update_session(session_id, short_title or "새 대화")
                if updated:
                    yield ("session_updated", {"session": updated.model_dump()})

            async for event in self._run_assistant_loop(session_id, enable_thinking=enable_thinking):
                yield event

    async def regenerate_turn(
        self,
        session_id: str,
        enable_thinking: bool = True,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        lock = self._get_lock(session_id)
        if lock.locked():
            yield ("error", {"message": "Session already has an active generation running."})
            return

        async with lock:
            if self.db.get_session(session_id) is None:
                yield ("error", {"message": "Session not found."})
                return

            history = self.db.list_messages(session_id)
            last_user = next((m for m in reversed(history) if m.role == "user"), None)
            if last_user is None:
                yield ("error", {"message": "No user message found to regenerate from."})
                return

            self.db.delete_messages_from(session_id, last_user.id, inclusive=False)
            async for event in self._run_assistant_loop(session_id, enable_thinking=enable_thinking):
                yield event

    async def _run_assistant_loop(
        self,
        session_id: str,
        enable_thinking: bool = True,
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        cancel_event = asyncio.Event()
        self._cancel_events[session_id] = cancel_event

        try:
            settings = self.db.get_settings()
            disabled_tools = set(settings.disabled_tools)
            client = self._client_factory(settings)
            openai_tools = self.registry.to_openai_tools(disabled_tools=disabled_tools)

            for step in range(1, settings.max_steps + 1):
                if cancel_event.is_set():
                    yield ("done", {"cancelled": True})
                    return

                history = self.db.list_messages(session_id)
                session_obj = self.db.get_session(session_id)
                openai_messages = _format_openai_messages(
                    history,
                    settings,
                    enable_thinking=enable_thinking,
                    session_system_prompt=session_obj.system_prompt if session_obj else "",
                )

                yield ("assistant_start", {"step": step})

                content_parts: list[str] = []
                thinking_parts: list[str] = []
                tool_calls_out: list[dict[str, Any]] = []
                step_usage: dict[str, int] | None = None

                stream_kwargs: dict[str, Any] = {
                    "messages": openai_messages,
                    "model": settings.model,
                    "tools": openai_tools if openai_tools else None,
                    "temperature": settings.temperature,
                }
                if "enable_thinking" in inspect.signature(client.stream_chat).parameters:
                    stream_kwargs["enable_thinking"] = enable_thinking

                async for ev in client.stream_chat(**stream_kwargs):
                    if cancel_event.is_set():
                        break
                    if ev.kind == "thinking":
                        thinking_parts.append(ev.text)
                        yield ("thinking_delta", {"delta": ev.text})
                    elif ev.kind == "content":
                        content_parts.append(ev.text)
                        yield ("content_delta", {"delta": ev.text})
                    elif ev.kind == "done":
                        step_usage = ev.usage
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

                # Record and emit token usage (real if provider supports it, else estimated)
                estimated = step_usage is None
                if step_usage is not None:
                    prompt_tokens = step_usage["prompt_tokens"]
                    completion_tokens = step_usage["completion_tokens"]
                    total_tokens = step_usage["total_tokens"]
                else:
                    prompt_tokens = estimate_tokens(openai_messages)
                    completion_tokens = max(1, (len(full_content) + len(full_thinking)) // 3)
                    total_tokens = prompt_tokens + completion_tokens
                self.db.update_session_tokens(session_id, prompt_tokens, completion_tokens)
                yield (
                    "usage",
                    {
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": total_tokens,
                        "estimated": estimated,
                    },
                )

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

                    if self.registry.requires_approval(
                        tc_name, settings.approval_mode
                    ) and not self.approvals.is_tool_allowed_for_session(session_id, tc_name):
                        diff_preview = preview_file_diff(
                            tc_name,
                            tc_args,
                            settings.workspace_dir,
                            restrict_to_workspace=settings.restrict_to_workspace,
                        )
                        approval_id, future = self.approvals.create(
                            session_id=session_id,
                            tool_call_id=tc_id,
                            tool_name=tc_name,
                            arguments=tc_args,
                            diff_preview=diff_preview,
                        )
                        yield (
                            "approval_required",
                            {
                                "approval_id": approval_id,
                                "tool_call_id": tc_id,
                                "tool_name": tc_name,
                                "arguments": tc_args,
                                "diff_preview": diff_preview,
                            },
                        )
                        try:
                            decision: ApprovalDecision = await future
                        finally:
                            self.approvals.cleanup(session_id, approval_id)

                        if decision.approved and decision.allow_for_session:
                            self.approvals.allow_tool_for_session(session_id, tc_name)

                        yield (
                            "approval_resolved",
                            {
                                "approval_id": approval_id,
                                "tool_call_id": tc_id,
                                "tool_name": tc_name,
                                "approved": decision.approved,
                                "reason": decision.reason,
                                "allow_for_session": bool(decision.approved and decision.allow_for_session),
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

                    snapshot = capture_file_snapshot(
                        tc_name,
                        tc_args,
                        settings.workspace_dir,
                        restrict_to_workspace=settings.restrict_to_workspace,
                    )

                    output_queue: asyncio.Queue[str | None] = asyncio.Queue()

                    async def _on_tool_output(chunk: str) -> None:
                        await output_queue.put(chunk)

                    async def _run_tool() -> str:
                        try:
                            return await self.registry.execute(
                                tc_name,
                                tc_args,
                                settings.workspace_dir,
                                restrict_to_workspace=settings.restrict_to_workspace,
                                disabled_tools=disabled_tools,
                                on_output=_on_tool_output,
                            )
                        finally:
                            await output_queue.put(None)

                    tool_task = asyncio.create_task(_run_tool())
                    while True:
                        chunk = await output_queue.get()
                        if chunk is None:
                            break
                        yield (
                            "tool_output_delta",
                            {"tool_call_id": tc_id, "chunk": chunk},
                        )
                    result_text = await tool_task
                    status = "error" if result_text.startswith("Error:") else "done"
                    if status == "done" and snapshot is not None:
                        snap_path, snap_existed, snap_content = snapshot
                        self.db.add_checkpoint(
                            tool_call_id=tc_id,
                            session_id=session_id,
                            file_path=snap_path,
                            existed=snap_existed,
                            original_content=snap_content,
                        )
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

    async def compact_session(self, session_id: str, keep_recent: int = 4) -> CompactResponse:
        history = self.db.list_messages(session_id)
        if not history:
            return CompactResponse(
                summary="",
                removed_count=0,
                remaining_count=0,
                estimated_tokens=0,
            )

        # Keep recent tail while never splitting an assistant tool_call from its tool result
        cut_idx = max(0, len(history) - keep_recent) if keep_recent > 0 else len(history)
        while cut_idx > 0 and cut_idx < len(history) and history[cut_idx].role == "tool":
            cut_idx -= 1

        to_summarize = history[:cut_idx]
        if not to_summarize:
            settings = self.db.get_settings()
            est = estimate_tokens(_format_openai_messages(history, settings))
            return CompactResponse(
                summary="",
                removed_count=0,
                remaining_count=len(history),
                estimated_tokens=est,
            )

        transcript_lines: list[str] = []
        for m in to_summarize:
            label = f"tool({m.tool_name})" if m.role == "tool" else m.role
            body = (m.content or "").strip()
            if len(body) > 1500:
                body = body[:1500] + "... [truncated]"
            if m.tool_calls:
                calls = ", ".join(tc.name for tc in m.tool_calls)
                body = (body + f" [called tools: {calls}]").strip()
            transcript_lines.append(f"[{label}]: {body}")

        settings = self.db.get_settings()
        client = self._client_factory(settings)
        summary_prompt = [
            {
                "role": "system",
                "content": (
                    "Summarize the following conversation concisely so an AI assistant can continue "
                    "without losing key facts, file paths, decisions, errors, or pending tasks. "
                    "Use bullet points in the same language as the conversation."
                ),
            },
            {"role": "user", "content": "\n".join(transcript_lines)},
        ]
        summary_text = await client.complete_text(
            messages=summary_prompt,
            model=settings.model,
            temperature=0.2,
        )
        if not summary_text:
            summary_text = "이전 대화가 요약되었습니다."

        first_created = to_summarize[0].created_at
        remove_ids = [m.id for m in to_summarize]
        self.db.replace_messages_with_summary(
            session_id=session_id,
            remove_ids=remove_ids,
            summary_text=summary_text,
            first_created_at=first_created,
        )

        remaining = self.db.list_messages(session_id)
        est = estimate_tokens(_format_openai_messages(remaining, settings))
        self.db.update_session_tokens(session_id, est, 0)
        return CompactResponse(
            summary=summary_text,
            removed_count=len(remove_ids),
            remaining_count=len(remaining),
            estimated_tokens=est,
        )
