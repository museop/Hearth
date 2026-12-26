export type ApprovalMode = 'risky_only' | 'always' | 'never'
export type McpTransport = 'stdio' | 'http' | 'sse'

export interface Settings {
  base_url: string
  api_key: string
  has_api_key?: boolean
  model: string
  embedding_model: string
  active_profile_id?: string | null
  system_prompt: string
  workspace_dir: string
  restrict_to_workspace: boolean
  load_workspace_instructions: boolean
  approval_mode: ApprovalMode
  disabled_tools: string[]
  max_steps: number
  temperature: number
}

export interface ProviderProfile {
  id: string
  name: string
  base_url: string
  api_key: string
  has_api_key?: boolean
  default_model: string
  created_at: string
}

export interface Session {
  id: string
  title: string
  system_prompt?: string
  prompt_tokens: number
  completion_tokens: number
  created_at: string
  updated_at: string
}

export interface PromptPreset {
  id: string
  command: string
  title: string
  content: string
  created_at: string
}

export interface CompactResult {
  summary: string
  removed_count: number
  remaining_count: number
  estimated_tokens: number
}

export interface ToolCallData {
  id: string
  name: string
  arguments: Record<string, unknown> | string
}

export interface AttachmentData {
  kind: 'image' | 'text'
  name: string
  mime_type: string
  content: string
}

export interface Message {
  id: string
  session_id: string
  role: 'system' | 'user' | 'assistant' | 'tool'
  content: string
  thinking: string
  tool_calls: ToolCallData[]
  attachments?: AttachmentData[]
  tool_call_id?: string | null
  tool_name?: string | null
  status: string
  created_at: string
}

export interface McpToolSummary {
  name: string
  original_name: string
  description: string
}

export interface McpPromptSummary {
  server_id: string
  server_name: string
  name: string
  description: string
  arguments: string[]
}

export interface McpResourceSummary {
  server_id: string
  server_name: string
  uri: string
  name: string
  description: string
  mime_type: string
}

export interface McpServer {
  id: string
  name: string
  transport: McpTransport
  command: string
  args: string[]
  env: Record<string, string>
  url: string
  headers: Record<string, string>
  enabled: boolean
  connected: boolean
  error?: string | null
  tools: McpToolSummary[]
  prompts?: McpPromptSummary[]
  resources?: McpResourceSummary[]
  created_at: string
}

export interface ToolInfo {
  name: string
  description: string
  risk_level: 'safe' | 'risky'
  source: string
  enabled: boolean
}

export interface PendingApproval {
  approval_id: string
  tool_call_id: string
  tool_name: string
  arguments: Record<string, unknown>
  diff_preview?: string | null
}

export interface FileCheckpoint {
  tool_call_id: string
  session_id: string
  file_path: string
  existed: boolean
  reverted: boolean
  created_at: string
}

export interface OllamaRunningModel {
  name: string
  size: number
  size_vram: number
  expires_at: string
}

export interface OllamaStatus {
  available: boolean
  origin: string
  models: OllamaRunningModel[]
  error?: string | null
}

export interface RagStatus {
  workspace_dir: string
  embedding_model: string
  file_count: number
  chunk_count: number
  updated_at?: string | null
}

export interface StreamingDraft {
  thinking: string
  content: string
  isThinking: boolean
}
