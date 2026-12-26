from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


ApprovalMode = Literal["risky_only", "always", "never"]
McpTransport = Literal["stdio", "http", "sse"]


class Settings(BaseModel):
    base_url: str = "http://127.0.0.1:11434/v1"
    api_key: str = "ollama"
    has_api_key: bool = True
    model: str = "qwen3:8b"
    embedding_model: str = "nomic-embed-text"
    active_profile_id: str | None = None
    system_prompt: str = ""
    workspace_dir: str = ""
    restrict_to_workspace: bool = True
    load_workspace_instructions: bool = True
    approval_mode: ApprovalMode = "risky_only"
    disabled_tools: list[str] = Field(default_factory=list)
    max_steps: int = Field(default=15, ge=1, le=50)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)


class SettingsUpdate(BaseModel):
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    embedding_model: str | None = None
    active_profile_id: str | None = None
    system_prompt: str | None = None
    workspace_dir: str | None = None
    restrict_to_workspace: bool | None = None
    load_workspace_instructions: bool | None = None
    approval_mode: ApprovalMode | None = None
    disabled_tools: list[str] | None = None
    max_steps: int | None = Field(default=None, ge=1, le=50)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)


class ProviderProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    base_url: str = Field(min_length=1)
    api_key: str = ""
    default_model: str = Field(min_length=1)


class ProviderProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    base_url: str | None = Field(default=None, min_length=1)
    api_key: str | None = None
    default_model: str | None = Field(default=None, min_length=1)


class ProviderProfileResponse(BaseModel):
    id: str
    name: str
    base_url: str
    api_key: str
    has_api_key: bool = True
    default_model: str
    created_at: str


class ActivateProfileRequest(BaseModel):
    model: str | None = None


class SessionCreate(BaseModel):
    title: str = "새 대화"


class SessionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    system_prompt: str | None = None


class SessionResponse(BaseModel):
    id: str
    title: str
    system_prompt: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    created_at: str
    updated_at: str


class PromptPresetCreate(BaseModel):
    command: str = Field(min_length=1, max_length=40, pattern=r"^[a-zA-Z0-9_-]+$")
    title: str = Field(min_length=1, max_length=80)
    content: str = Field(min_length=1)


class PromptPresetUpdate(BaseModel):
    command: str | None = Field(default=None, min_length=1, max_length=40, pattern=r"^[a-zA-Z0-9_-]+$")
    title: str | None = Field(default=None, min_length=1, max_length=80)
    content: str | None = Field(default=None, min_length=1)


class PromptPresetResponse(BaseModel):
    id: str
    command: str
    title: str
    content: str
    created_at: str


class CompactRequest(BaseModel):
    keep_recent: int = Field(default=4, ge=0, le=20)


class CompactResponse(BaseModel):
    summary: str
    removed_count: int
    remaining_count: int
    estimated_tokens: int


class ToolCallData(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any] | str


class AttachmentData(BaseModel):
    kind: Literal["image", "text"]
    name: str
    mime_type: str = "text/plain"
    content: str


class MessageResponse(BaseModel):
    id: str
    session_id: str
    role: Literal["system", "user", "assistant", "tool"]
    content: str = ""
    thinking: str = ""
    tool_calls: list[ToolCallData] = Field(default_factory=list)
    attachments: list[AttachmentData] = Field(default_factory=list)
    tool_call_id: str | None = None
    tool_name: str | None = None
    status: str = "done"
    created_at: str


class ChatRequest(BaseModel):
    content: str = ""
    attachments: list[AttachmentData] = Field(default_factory=list)
    enable_thinking: bool = True


class RegenerateRequest(BaseModel):
    enable_thinking: bool = True


class TruncateMessagesRequest(BaseModel):
    message_id: str
    inclusive: bool = True


class ApprovalDecision(BaseModel):
    approved: bool
    reason: str = ""
    allow_for_session: bool = False


class PendingApprovalResponse(BaseModel):
    approval_id: str
    tool_call_id: str
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    diff_preview: str | None = None


class SessionPendingResponse(BaseModel):
    running: bool
    pending_approvals: list[PendingApprovalResponse] = Field(default_factory=list)


class McpServerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    transport: McpTransport = "stdio"
    command: str = ""
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    url: str = ""
    headers: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True


class McpServerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    transport: McpTransport | None = None
    command: str | None = None
    args: list[str] | None = None
    env: dict[str, str] | None = None
    url: str | None = None
    headers: dict[str, str] | None = None
    enabled: bool | None = None


class McpToolSummary(BaseModel):
    name: str
    original_name: str
    description: str


class McpPromptSummary(BaseModel):
    server_id: str
    server_name: str
    name: str
    description: str = ""
    arguments: list[str] = Field(default_factory=list)


class McpResourceSummary(BaseModel):
    server_id: str
    server_name: str
    uri: str
    name: str
    description: str = ""
    mime_type: str = ""


class McpPromptRenderRequest(BaseModel):
    arguments: dict[str, str] = Field(default_factory=dict)


class McpResourceReadRequest(BaseModel):
    uri: str = Field(min_length=1)


class McpServerResponse(BaseModel):
    id: str
    name: str
    transport: McpTransport
    command: str
    args: list[str]
    env: dict[str, str]
    url: str
    headers: dict[str, str]
    enabled: bool
    connected: bool = False
    error: str | None = None
    tools: list[McpToolSummary] = Field(default_factory=list)
    prompts: list[McpPromptSummary] = Field(default_factory=list)
    resources: list[McpResourceSummary] = Field(default_factory=list)
    created_at: str


class ToolInfo(BaseModel):
    name: str
    description: str
    risk_level: Literal["safe", "risky"]
    source: str
    enabled: bool = True


class FileCheckpointResponse(BaseModel):
    tool_call_id: str
    session_id: str
    file_path: str
    existed: bool
    reverted: bool
    created_at: str


class OllamaRunningModel(BaseModel):
    name: str
    size: int = 0
    size_vram: int = 0
    expires_at: str = ""


class OllamaStatusResponse(BaseModel):
    available: bool
    origin: str
    models: list[OllamaRunningModel] = Field(default_factory=list)
    error: str | None = None


class OllamaUnloadRequest(BaseModel):
    model: str = Field(min_length=1)


class OllamaPreloadRequest(BaseModel):
    model: str = Field(min_length=1)
    keep_alive: str | int = -1


class RagStatusResponse(BaseModel):
    workspace_dir: str
    embedding_model: str
    file_count: int = 0
    chunk_count: int = 0
    updated_at: str | None = None
