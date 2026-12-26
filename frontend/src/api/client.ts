import type {
  AttachmentData,
  CompactResult,
  FileCheckpoint,
  McpPromptSummary,
  McpServer,
  McpTransport,
  Message,
  OllamaStatus,
  PendingApproval,
  PromptPreset,
  ProviderProfile,
  RagStatus,
  Session,
  Settings,
  ToolInfo,
} from '../types'

async function jsonRequest<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  })
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const body = await res.json()
      if (body?.detail) detail = String(body.detail)
    } catch {
      // ignore json parse error
    }
    throw new Error(detail)
  }
  if (res.status === 204) {
    return undefined as T
  }
  return res.json() as Promise<T>
}

export const api = {
  // Sessions
  listSessions: (q?: string) => {
    const qs = q?.trim() ? `?q=${encodeURIComponent(q.trim())}` : ''
    return jsonRequest<Session[]>(`/api/sessions${qs}`)
  },
  exportSessionUrl: (sessionId: string, format: 'markdown' | 'json') =>
    `/api/sessions/${sessionId}/export?format=${format}`,
  createSession: (title = '새 대화') =>
    jsonRequest<Session>('/api/sessions', {
      method: 'POST',
      body: JSON.stringify({ title }),
    }),
  renameSession: (id: string, title: string) =>
    jsonRequest<Session>(`/api/sessions/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ title }),
    }),
  updateSession: (id: string, patch: { title?: string; system_prompt?: string }) =>
    jsonRequest<Session>(`/api/sessions/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  deleteSession: (id: string) =>
    jsonRequest<void>(`/api/sessions/${id}`, { method: 'DELETE' }),
  listMessages: (sessionId: string) =>
    jsonRequest<Message[]>(`/api/sessions/${sessionId}/messages`),
  getSessionPending: (sessionId: string) =>
    jsonRequest<{ running: boolean; pending_approvals: PendingApproval[] }>(
      `/api/sessions/${sessionId}/pending`,
    ),
  compactSession: (sessionId: string, keepRecent = 4) =>
    jsonRequest<CompactResult>(`/api/sessions/${sessionId}/compact`, {
      method: 'POST',
      body: JSON.stringify({ keep_recent: keepRecent }),
    }),
  truncateMessages: (sessionId: string, messageId: string, inclusive = true) =>
    jsonRequest<Message[]>(`/api/sessions/${sessionId}/truncate`, {
      method: 'POST',
      body: JSON.stringify({ message_id: messageId, inclusive }),
    }),

  // Chat controls
  stopChat: (sessionId: string) =>
    jsonRequest<{ stopped: boolean }>(`/api/sessions/${sessionId}/stop`, {
      method: 'POST',
    }),
  resolveApproval: (approvalId: string, approved: boolean, reason = '', allowForSession = false) =>
    jsonRequest<{ resolved: boolean }>(`/api/approvals/${approvalId}`, {
      method: 'POST',
      body: JSON.stringify({ approved, reason, allow_for_session: allowForSession }),
    }),
  listCheckpoints: (sessionId: string) =>
    jsonRequest<FileCheckpoint[]>(`/api/sessions/${sessionId}/checkpoints`),
  revertCheckpoint: (toolCallId: string) =>
    jsonRequest<FileCheckpoint>(`/api/checkpoints/${toolCallId}/revert`, {
      method: 'POST',
    }),

  // Settings & Models & Tools
  getSettings: () => jsonRequest<Settings>('/api/settings'),
  updateSettings: (patch: Partial<Settings>) =>
    jsonRequest<Settings>('/api/settings', {
      method: 'PUT',
      body: JSON.stringify(patch),
    }),
  listProfiles: () => jsonRequest<ProviderProfile[]>('/api/profiles'),
  createProfile: (payload: {
    name: string
    base_url: string
    api_key: string
    default_model: string
  }) =>
    jsonRequest<ProviderProfile>('/api/profiles', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateProfile: (
    id: string,
    payload: Partial<{
      name: string
      base_url: string
      api_key: string
      default_model: string
    }>,
  ) =>
    jsonRequest<ProviderProfile>(`/api/profiles/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteProfile: (id: string) =>
    jsonRequest<void>(`/api/profiles/${id}`, { method: 'DELETE' }),
  activateProfile: (id: string, model?: string) =>
    jsonRequest<Settings>(`/api/profiles/${id}/activate`, {
      method: 'POST',
      body: JSON.stringify(model ? { model } : {}),
    }),
  listModels: (baseUrl?: string, apiKey?: string) => {
    const params = new URLSearchParams()
    if (baseUrl) params.set('base_url', baseUrl)
    if (apiKey) params.set('api_key', apiKey)
    const qs = params.toString()
    return jsonRequest<{ models: string[] }>(`/api/models${qs ? `?${qs}` : ''}`)
  },
  listTools: () => jsonRequest<ToolInfo[]>('/api/tools'),
  getWorkspaceInstructions: () =>
    jsonRequest<{ filename: string | null; chars: number; enabled: boolean }>(
      '/api/workspace/instructions',
    ),
  getRagStatus: () => jsonRequest<RagStatus>('/api/rag/status'),
  indexRagWorkspace: () =>
    jsonRequest<RagStatus>('/api/rag/index', { method: 'POST' }),
  getOllamaPs: () => jsonRequest<OllamaStatus>('/api/ollama/ps'),
  unloadOllamaModel: (model: string) =>
    jsonRequest<{ unloaded: boolean; model: string }>('/api/ollama/unload', {
      method: 'POST',
      body: JSON.stringify({ model }),
    }),
  preloadOllamaModel: (model: string, keepAlive: string | number = -1) =>
    jsonRequest<{ loaded: boolean; model: string }>('/api/ollama/preload', {
      method: 'POST',
      body: JSON.stringify({ model, keep_alive: keepAlive }),
    }),
  listPresets: () => jsonRequest<PromptPreset[]>('/api/presets'),
  createPreset: (payload: { command: string; title: string; content: string }) =>
    jsonRequest<PromptPreset>('/api/presets', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deletePreset: (id: string) =>
    jsonRequest<void>(`/api/presets/${id}`, { method: 'DELETE' }),

  // MCP
  listMcpServers: () => jsonRequest<McpServer[]>('/api/mcp/servers'),
  addMcpServer: (payload: {
    name: string
    transport: McpTransport
    command?: string
    args?: string[]
    env?: Record<string, string>
    url?: string
    headers?: Record<string, string>
    enabled?: boolean
  }) =>
    jsonRequest<McpServer>('/api/mcp/servers', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateMcpServer: (
    id: string,
    payload: Partial<{
      name: string
      transport: McpTransport
      command: string
      args: string[]
      env: Record<string, string>
      url: string
      headers: Record<string, string>
      enabled: boolean
    }>,
  ) =>
    jsonRequest<McpServer>(`/api/mcp/servers/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteMcpServer: (id: string) =>
    jsonRequest<void>(`/api/mcp/servers/${id}`, { method: 'DELETE' }),
  reconnectMcpServer: (id: string) =>
    jsonRequest<McpServer>(`/api/mcp/servers/${id}/reconnect`, {
      method: 'POST',
    }),
  listMcpPrompts: () => jsonRequest<McpPromptSummary[]>('/api/mcp/prompts'),
  renderMcpPrompt: (serverId: string, promptName: string, args: Record<string, string> = {}) =>
    jsonRequest<{ text: string }>(`/api/mcp/servers/${serverId}/prompts/${promptName}`, {
      method: 'POST',
      body: JSON.stringify({ arguments: args }),
    }),
}

async function consumeSseResponse(
  res: Response,
  onEvent: (event: string, data: Record<string, unknown>) => void,
): Promise<void> {
  if (!res.ok || !res.body) {
    throw new Error(`Chat stream failed: ${res.status} ${res.statusText}`)
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    const frames = buffer.split('\n\n')
    buffer = frames.pop() ?? ''

    for (const frame of frames) {
      let eventName = 'message'
      const dataLines: string[] = []
      for (const rawLine of frame.split('\n')) {
        const line = rawLine.trimEnd()
        if (line.startsWith('event:')) {
          eventName = line.slice(6).trim()
        } else if (line.startsWith('data:')) {
          dataLines.push(line.slice(5).trim())
        }
      }
      if (dataLines.length > 0) {
        try {
          const parsed = JSON.parse(dataLines.join('\n')) as Record<string, unknown>
          onEvent(eventName, parsed)
        } catch {
          // ignore malformed SSE chunk
        }
      }
    }
  }
}

export async function streamChatTurn(
  sessionId: string,
  content: string,
  onEvent: (event: string, data: Record<string, unknown>) => void,
  signal?: AbortSignal,
  enableThinking = true,
  attachments: AttachmentData[] = [],
): Promise<void> {
  const res = await fetch(`/api/sessions/${sessionId}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content, attachments, enable_thinking: enableThinking }),
    signal,
  })
  await consumeSseResponse(res, onEvent)
}

export async function streamRegenerateTurn(
  sessionId: string,
  onEvent: (event: string, data: Record<string, unknown>) => void,
  signal?: AbortSignal,
  enableThinking = true,
): Promise<void> {
  const res = await fetch(`/api/sessions/${sessionId}/regenerate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enable_thinking: enableThinking }),
    signal,
  })
  await consumeSseResponse(res, onEvent)
}
