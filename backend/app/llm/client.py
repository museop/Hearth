from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from openai import AsyncOpenAI


OPEN_TAG = "<think>"
CLOSE_TAG = "</think>"


class ThinkStreamParser:
    """Splits inline <think>...</think> blocks cleanly across arbitrary stream chunks."""

    def __init__(self) -> None:
        self._in_think = False
        self._buffer = ""

    def feed(self, text: str) -> list[tuple[str, str]]:
        """Returns a list of (kind, chunk) where kind is 'thinking' or 'content'."""
        if not text:
            return []
        self._buffer += text
        out: list[tuple[str, str]] = []

        while self._buffer:
            if not self._in_think:
                idx = self._buffer.find(OPEN_TAG)
                if idx != -1:
                    if idx > 0:
                        out.append(("content", self._buffer[:idx]))
                    self._buffer = self._buffer[idx + len(OPEN_TAG) :]
                    self._in_think = True
                    continue

                keep = self._partial_suffix_len(self._buffer, OPEN_TAG)
                emit_len = len(self._buffer) - keep
                if emit_len > 0:
                    out.append(("content", self._buffer[:emit_len]))
                    self._buffer = self._buffer[emit_len:]
                break
            else:
                idx = self._buffer.find(CLOSE_TAG)
                if idx != -1:
                    if idx > 0:
                        out.append(("thinking", self._buffer[:idx]))
                    self._buffer = self._buffer[idx + len(CLOSE_TAG) :]
                    self._in_think = False
                    continue

                keep = self._partial_suffix_len(self._buffer, CLOSE_TAG)
                emit_len = len(self._buffer) - keep
                if emit_len > 0:
                    out.append(("thinking", self._buffer[:emit_len]))
                    self._buffer = self._buffer[emit_len:]
                break

        return out

    def flush(self) -> list[tuple[str, str]]:
        if not self._buffer:
            return []
        kind = "thinking" if self._in_think else "content"
        chunk = self._buffer
        self._buffer = ""
        return [(kind, chunk)]

    @staticmethod
    def _partial_suffix_len(buf: str, tag: str) -> int:
        max_len = min(len(buf), len(tag) - 1)
        for length in range(max_len, 0, -1):
            if buf.endswith(tag[:length]):
                return length
        return 0


@dataclass
class AssembledToolCall:
    id: str
    name: str
    arguments_raw: str

    def parsed_arguments(self) -> dict[str, Any]:
        if not self.arguments_raw.strip():
            return {}
        try:
            parsed = json.loads(self.arguments_raw)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except json.JSONDecodeError:
            return {"_raw": self.arguments_raw}


@dataclass
class LLMStreamEvent:
    kind: str  # "thinking" | "content" | "done"
    text: str = ""
    tool_calls: list[AssembledToolCall] = field(default_factory=list)
    usage: dict[str, int] | None = None


class OpenAICompatClient:
    def __init__(self, base_url: str, api_key: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or "ollama"
        self._client = AsyncOpenAI(
            base_url=self.base_url,
            api_key=self.api_key,
            timeout=300.0,
        )

    async def list_models(self) -> list[str]:
        resp = await self._client.models.list()
        models = [m.id for m in resp.data if getattr(m, "id", None)]
        return sorted(set(models))

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        model: str,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.7,
        enable_thinking: bool = True,
    ) -> AsyncIterator[LLMStreamEvent]:
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            kwargs["tools"] = tools
        if not enable_thinking:
            kwargs["extra_body"] = {"think": False}

        try:
            stream = await self._client.chat.completions.create(**kwargs)
        except Exception:
            kwargs.pop("stream_options", None)
            kwargs.pop("extra_body", None)
            stream = await self._client.chat.completions.create(**kwargs)

        parser = ThinkStreamParser()
        tool_accum: dict[int, dict[str, str]] = {}
        usage_data: dict[str, int] | None = None

        async for chunk in stream:
            raw_usage = getattr(chunk, "usage", None)
            if raw_usage is not None:
                prompt_t = int(getattr(raw_usage, "prompt_tokens", 0) or 0)
                comp_t = int(getattr(raw_usage, "completion_tokens", 0) or 0)
                total_t = int(getattr(raw_usage, "total_tokens", 0) or (prompt_t + comp_t))
                if total_t > 0 or prompt_t > 0:
                    usage_data = {
                        "prompt_tokens": prompt_t,
                        "completion_tokens": comp_t,
                        "total_tokens": total_t,
                    }

            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta

            # 1. Explicit reasoning fields (Ollama Qwen3 / DeepSeek / vLLM / OpenAI)
            reasoning_text = (
                getattr(delta, "reasoning", None)
                or getattr(delta, "reasoning_content", None)
            )
            if not reasoning_text and hasattr(delta, "model_extra") and isinstance(delta.model_extra, dict):
                reasoning_text = (
                    delta.model_extra.get("reasoning")
                    or delta.model_extra.get("reasoning_content")
                )
            if reasoning_text:
                yield LLMStreamEvent(kind="thinking", text=str(reasoning_text))

            # 2. Content field (also parse inline <think>...</think> tags if present)
            content_text = getattr(delta, "content", None)
            if content_text:
                for part_kind, part_text in parser.feed(content_text):
                    yield LLMStreamEvent(kind=part_kind, text=part_text)

            # 3. Streaming tool calls accumulation
            delta_tool_calls = getattr(delta, "tool_calls", None)
            if delta_tool_calls:
                for tc in delta_tool_calls:
                    idx = tc.index if tc.index is not None else 0
                    entry = tool_accum.setdefault(
                        idx,
                        {"id": f"call_{uuid.uuid4().hex[:12]}", "name": "", "arguments": ""},
                    )
                    if tc.id:
                        entry["id"] = tc.id
                    if tc.function:
                        if tc.function.name:
                            entry["name"] += tc.function.name
                        if tc.function.arguments:
                            entry["arguments"] += tc.function.arguments

        for part_kind, part_text in parser.flush():
            yield LLMStreamEvent(kind=part_kind, text=part_text)

        assembled = [
            AssembledToolCall(
                id=entry["id"],
                name=entry["name"],
                arguments_raw=entry["arguments"],
            )
            for _, entry in sorted(tool_accum.items())
            if entry["name"]
        ]
        yield LLMStreamEvent(kind="done", tool_calls=assembled, usage=usage_data)

    async def complete_text(
        self,
        messages: list[dict[str, Any]],
        model: str,
        temperature: float = 0.2,
    ) -> str:
        resp = await self._client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            stream=False,
        )
        if not resp.choices:
            return ""
        content = getattr(resp.choices[0].message, "content", None) or ""
        # Strip any inline <think> blocks from summary output
        parser = ThinkStreamParser()
        parts = [t for k, t in parser.feed(content) + parser.flush() if k == "content"]
        return "".join(parts).strip()

    async def embed_texts(self, texts: list[str], model: str) -> list[list[float]]:
        if not texts:
            return []
        resp = await self._client.embeddings.create(model=model, input=texts)
        ordered = sorted(resp.data, key=lambda item: getattr(item, "index", 0))
        return [list(item.embedding) for item in ordered]
