import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import {
  Bot,
  Brain,
  Download,
  FileText,
  Loader2,
  Minimize2,
  Paperclip,
  RefreshCw,
  Send,
  ShieldCheck,
  SlidersHorizontal,
  Square,
  Sparkles,
  X,
} from 'lucide-react'
import { api, streamChatTurn, streamRegenerateTurn } from './api/client'
import { McpModal } from './components/McpModal'
import { MessageBubble } from './components/MessageBubble'
import { SessionPromptModal } from './components/SessionPromptModal'
import { SettingsModal } from './components/SettingsModal'
import { Sidebar } from './components/Sidebar'
import { ThinkingBlock } from './components/ThinkingBlock'
import type {
  AttachmentData,
  FileCheckpoint,
  McpPromptSummary,
  McpServer,
  Message,
  PendingApproval,
  PromptPreset,
  ProviderProfile,
  Session,
  Settings,
  StreamingDraft,
  ToolInfo,
} from './types'

const INITIAL_SETTINGS: Settings = {
  base_url: 'http://127.0.0.1:11434/v1',
  api_key: 'ollama',
  model: 'qwen3:8b',
  embedding_model: 'nomic-embed-text',
  system_prompt: '',
  workspace_dir: '',
  restrict_to_workspace: true,
  load_workspace_instructions: true,
  approval_mode: 'risky_only',
  disabled_tools: [],
  max_steps: 15,
  temperature: 0.7,
}

export function App() {
  const [sessions, setSessions] = useState<Session[]>([])
  const [searchQuery, setSearchQuery] = useState('')
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null)
  const [messages, setMessages] = useState<Message[]>([])
  const [settings, setSettings] = useState<Settings>(INITIAL_SETTINGS)
  const [profiles, setProfiles] = useState<ProviderProfile[]>([])
  const [presets, setPresets] = useState<PromptPreset[]>([])
  const [availableModels, setAvailableModels] = useState<string[]>([])
  const [loadingHeaderModels, setLoadingHeaderModels] = useState(false)
  const [tools, setTools] = useState<ToolInfo[]>([])
  const [mcpServers, setMcpServers] = useState<McpServer[]>([])
  const [mcpPrompts, setMcpPrompts] = useState<McpPromptSummary[]>([])

  const [input, setInput] = useState('')
  const [attachments, setAttachments] = useState<AttachmentData[]>([])
  const [isDragging, setIsDragging] = useState(false)
  const [enableThinking, setEnableThinking] = useState<boolean>(() => {
    try {
      return localStorage.getItem('hearth_enable_thinking') !== 'false'
    } catch {
      return true
    }
  })
  const [isStreaming, setIsStreaming] = useState(false)
  const [compacting, setCompacting] = useState(false)
  const [draft, setDraft] = useState<StreamingDraft | null>(null)
  const [runningToolIds, setRunningToolIds] = useState<Set<string>>(new Set())
  const [liveToolOutputs, setLiveToolOutputs] = useState<Record<string, string>>({})
  const [pendingApprovals, setPendingApprovals] = useState<PendingApproval[]>([])
  const [checkpoints, setCheckpoints] = useState<FileCheckpoint[]>([])
  const [sessionBusyRemote, setSessionBusyRemote] = useState(false)
  const [streamError, setStreamError] = useState<string | null>(null)

  const [settingsOpen, setSettingsOpen] = useState(false)
  const [mcpOpen, setMcpOpen] = useState(false)
  const [sessionPromptOpen, setSessionPromptOpen] = useState(false)

  const bottomRef = useRef<HTMLDivElement>(null)
  const abortRef = useRef<AbortController | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const readFilesAsAttachments = async (files: FileList | File[]) => {
    const list = Array.from(files)
    const next: AttachmentData[] = []
    for (const file of list) {
      if (file.type.startsWith('image/')) {
        if (file.size > 8 * 1024 * 1024) {
          setStreamError(`이미지 '${file.name}' 크기가 8MB를 초과합니다.`)
          continue
        }
        const dataUrl = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader()
          reader.onload = () => resolve(String(reader.result ?? ''))
          reader.onerror = () => reject(new Error('이미지 읽기 실패'))
          reader.readAsDataURL(file)
        })
        next.push({
          kind: 'image',
          name: file.name || 'image.png',
          mime_type: file.type,
          content: dataUrl,
        })
      } else {
        if (file.size > 150 * 1024) {
          setStreamError(`텍스트 파일 '${file.name}' 크기가 150KB를 초과합니다.`)
          continue
        }
        const text = await file.text()
        next.push({
          kind: 'text',
          name: file.name,
          mime_type: file.type || 'text/plain',
          content: text,
        })
      }
    }
    if (next.length > 0) {
      setAttachments((prev) => [...prev, ...next])
    }
  }

  const refreshMetadata = useCallback(async () => {
    const [cfg, profileList, presetList, toolList, mcpList, mcpPromptList] = await Promise.all([
      api.getSettings(),
      api.listProfiles(),
      api.listPresets(),
      api.listTools(),
      api.listMcpServers(),
      api.listMcpPrompts().catch(() => [] as McpPromptSummary[]),
    ])
    setSettings(cfg)
    setProfiles(profileList)
    setPresets(presetList)
    setTools(toolList)
    setMcpServers(mcpList)
    setMcpPrompts(mcpPromptList)
  }, [])

  const loadHeaderModels = useCallback(async () => {
    setLoadingHeaderModels(true)
    try {
      const res = await api.listModels()
      setAvailableModels(res.models)
    } catch {
      setAvailableModels([])
    } finally {
      setLoadingHeaderModels(false)
    }
  }, [])

  const handleQuickProfileChange = async (profileId: string) => {
    if (!profileId || isStreaming) return
    try {
      const updated = await api.activateProfile(profileId)
      setSettings(updated)
      setAvailableModels([])
      await loadHeaderModels()
    } catch (e) {
      setStreamError(e instanceof Error ? e.message : '프로필 전환 실패')
    }
  }

  const handleQuickModelChange = async (model: string) => {
    if (!model || isStreaming) return
    try {
      const updated = await api.updateSettings({ model })
      setSettings(updated)
    } catch (e) {
      setStreamError(e instanceof Error ? e.message : '모델 변경 실패')
    }
  }

  useEffect(() => {
    ;(async () => {
      try {
        const [sessionList] = await Promise.all([api.listSessions(), refreshMetadata()])
        setSessions(sessionList)
        if (sessionList.length > 0) {
          setActiveSessionId(sessionList[0].id)
        }
      } catch (e) {
        setStreamError(e instanceof Error ? e.message : '초기 데이터 로드 실패')
      }
    })()
  }, [refreshMetadata])

  useEffect(() => {
    const timer = setTimeout(() => {
      api
        .listSessions(searchQuery)
        .then(setSessions)
        .catch(() => {})
    }, 200)
    return () => clearTimeout(timer)
  }, [searchQuery])

  useEffect(() => {
    if (!activeSessionId) {
      setMessages([])
      setPendingApprovals([])
      setCheckpoints([])
      setSessionBusyRemote(false)
      return
    }
    let cancelled = false
    Promise.all([
      api.listMessages(activeSessionId),
      api.getSessionPending(activeSessionId),
      api.listCheckpoints(activeSessionId),
    ])
      .then(([msgs, pending, cps]) => {
        if (!cancelled) {
          setMessages(msgs)
          setPendingApprovals(pending.pending_approvals)
          setCheckpoints(cps)
          setSessionBusyRemote(pending.running)
        }
      })
      .catch((e) => {
        if (!cancelled) setStreamError(e instanceof Error ? e.message : '메시지 로드 실패')
      })
    return () => {
      cancelled = true
    }
  }, [activeSessionId])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, draft?.content, draft?.thinking, pendingApprovals])

  const toolResultsById = useMemo(() => {
    const map = new Map<string, Message>()
    for (const m of messages) {
      if (m.role === 'tool' && m.tool_call_id) {
        map.set(m.tool_call_id, m)
      }
    }
    return map
  }, [messages])

  const pendingApprovalsByToolId = useMemo(() => {
    const map = new Map<string, PendingApproval>()
    for (const p of pendingApprovals) {
      map.set(p.tool_call_id, p)
    }
    return map
  }, [pendingApprovals])

  const checkpointsByToolId = useMemo(() => {
    const map = new Map<string, FileCheckpoint>()
    for (const cp of checkpoints) {
      map.set(cp.tool_call_id, cp)
    }
    return map
  }, [checkpoints])

  const handleNewSession = async () => {
    const created = await api.createSession('새 대화')
    setSessions((prev) => [created, ...prev])
    setActiveSessionId(created.id)
    setMessages([])
    setStreamError(null)
  }

  const handleRenameSession = async (id: string, title: string) => {
    const updated = await api.renameSession(id, title)
    setSessions((prev) => prev.map((s) => (s.id === id ? updated : s)))
  }

  const handleDeleteSession = async (id: string) => {
    await api.deleteSession(id)
    setSessions((prev) => {
      const next = prev.filter((s) => s.id !== id)
      if (activeSessionId === id) {
        setActiveSessionId(next[0]?.id ?? null)
      }
      return next
    })
  }

  const runStream = async (
    sessionId: string,
    starter: (
      onEvent: (event: string, data: Record<string, unknown>) => void,
      signal: AbortSignal,
    ) => Promise<void>,
  ) => {
    setStreamError(null)
    setIsStreaming(true)
    setDraft(null)
    setRunningToolIds(new Set())
    setLiveToolOutputs({})
    setPendingApprovals([])

    const controller = new AbortController()
    abortRef.current = controller

    try {
      await starter((event, data) => {
        switch (event) {
          case 'user_message': {
            const msg = data.message as Message
            setMessages((prev) => [...prev, msg])
            break
          }
          case 'session_updated': {
            const updated = data.session as Session
            setSessions((prev) => [updated, ...prev.filter((s) => s.id !== updated.id)])
            break
          }
          case 'assistant_start': {
            setDraft({ thinking: '', content: '', isThinking: false })
            break
          }
          case 'thinking_delta': {
            const delta = String(data.delta ?? '')
            setDraft((prev) => ({
              thinking: (prev?.thinking ?? '') + delta,
              content: prev?.content ?? '',
              isThinking: true,
            }))
            break
          }
          case 'content_delta': {
            const delta = String(data.delta ?? '')
            setDraft((prev) => ({
              thinking: prev?.thinking ?? '',
              content: (prev?.content ?? '') + delta,
              isThinking: false,
            }))
            break
          }
          case 'assistant_done': {
            const msg = data.message as Message
            setDraft(null)
            setMessages((prev) => [...prev, msg])
            break
          }
          case 'approval_required': {
            const approval: PendingApproval = {
              approval_id: String(data.approval_id),
              tool_call_id: String(data.tool_call_id),
              tool_name: String(data.tool_name),
              arguments: (data.arguments as Record<string, unknown>) ?? {},
              diff_preview: typeof data.diff_preview === 'string' ? data.diff_preview : null,
            }
            setPendingApprovals((prev) => [...prev, approval])
            break
          }
          case 'approval_resolved': {
            const approvalId = String(data.approval_id)
            setPendingApprovals((prev) => prev.filter((a) => a.approval_id !== approvalId))
            break
          }
          case 'tool_start': {
            const tcId = String(data.tool_call_id)
            setRunningToolIds((prev) => new Set(prev).add(tcId))
            setLiveToolOutputs((prev) => ({ ...prev, [tcId]: '' }))
            break
          }
          case 'tool_output_delta': {
            const tcId = String(data.tool_call_id)
            const chunk = String(data.chunk ?? '')
            setLiveToolOutputs((prev) => ({
              ...prev,
              [tcId]: ((prev[tcId] ?? '') + chunk).slice(-16000),
            }))
            break
          }
          case 'tool_result': {
            const msg = data.message as Message
            setMessages((prev) => [...prev, msg])
            if (msg.tool_call_id) {
              setRunningToolIds((prev) => {
                const next = new Set(prev)
                next.delete(msg.tool_call_id!)
                return next
              })
              setLiveToolOutputs((prev) => {
                const next = { ...prev }
                delete next[msg.tool_call_id!]
                return next
              })
            }
            if (msg.tool_name === 'write_file' || msg.tool_name === 'edit_file') {
              api.listCheckpoints(sessionId).then(setCheckpoints).catch(() => {})
            }
            break
          }
          case 'usage': {
            const promptT = Number(data.prompt_tokens ?? 0)
            const compT = Number(data.completion_tokens ?? 0)
            setSessions((prev) =>
              prev.map((s) =>
                s.id === sessionId
                  ? { ...s, prompt_tokens: promptT, completion_tokens: compT }
                  : s,
              ),
            )
            break
          }
          case 'error': {
            setStreamError(String(data.message ?? '알 수 없는 오류가 발생했습니다.'))
            break
          }
          case 'done': {
            setDraft(null)
            break
          }
        }
      }, controller.signal)
    } catch (e) {
      if ((e as Error).name !== 'AbortError') {
        setStreamError(e instanceof Error ? e.message : '스트리밍 오류')
      }
    } finally {
      setIsStreaming(false)
      setDraft(null)
      setRunningToolIds(new Set())
      setLiveToolOutputs({})
      setPendingApprovals([])
      abortRef.current = null
    }
  }

  const handleSend = async (promptOverride?: string) => {
    const text = (promptOverride ?? input).trim()
    const currentAttachments = promptOverride ? [] : attachments
    if ((!text && currentAttachments.length === 0) || isStreaming) return

    let sessionId = activeSessionId
    if (!sessionId) {
      const created = await api.createSession('새 대화')
      setSessions((prev) => [created, ...prev])
      setActiveSessionId(created.id)
      sessionId = created.id
    }

    if (!promptOverride) {
      setInput('')
      setAttachments([])
    }
    await runStream(sessionId, (onEvent, signal) =>
      streamChatTurn(sessionId, text, onEvent, signal, enableThinking, currentAttachments),
    )
  }

  const handleRegenerate = async () => {
    if (!activeSessionId || isStreaming) return
    const lastUserIdx = [...messages].reverse().findIndex((m) => m.role === 'user')
    if (lastUserIdx === -1) return
    const keepCount = messages.length - lastUserIdx
    setMessages((prev) => prev.slice(0, keepCount))
    await runStream(activeSessionId, (onEvent, signal) =>
      streamRegenerateTurn(activeSessionId, onEvent, signal, enableThinking),
    )
  }

  const handleEditResend = async (messageId: string, newContent: string) => {
    if (!activeSessionId || isStreaming) return
    try {
      const remaining = await api.truncateMessages(activeSessionId, messageId, true)
      setMessages(remaining)
      await runStream(activeSessionId, (onEvent, signal) =>
        streamChatTurn(activeSessionId, newContent, onEvent, signal, enableThinking),
      )
    } catch (e) {
      setStreamError(e instanceof Error ? e.message : '수정 재전송 실패')
    }
  }

  const handleStop = async () => {
    if (activeSessionId) {
      await api.stopChat(activeSessionId).catch(() => {})
    }
    abortRef.current?.abort()
  }

  const refreshActiveSession = useCallback(async () => {
    if (!activeSessionId) return
    const [msgs, pending] = await Promise.all([
      api.listMessages(activeSessionId),
      api.getSessionPending(activeSessionId),
    ])
    setMessages(msgs)
    setPendingApprovals(pending.pending_approvals)
    setSessionBusyRemote(pending.running)
  }, [activeSessionId])

  const handleApprove = async (approvalId: string, allowForSession = false) => {
    await api.resolveApproval(approvalId, true, '', allowForSession)
    if (!isStreaming && activeSessionId) {
      setPendingApprovals((prev) => prev.filter((a) => a.approval_id !== approvalId))
      setTimeout(() => {
        refreshActiveSession().catch(() => {})
      }, 600)
    }
  }

  const handleReject = async (approvalId: string, reason: string) => {
    await api.resolveApproval(approvalId, false, reason)
    if (!isStreaming && activeSessionId) {
      setPendingApprovals((prev) => prev.filter((a) => a.approval_id !== approvalId))
      setTimeout(() => {
        refreshActiveSession().catch(() => {})
      }, 600)
    }
  }

  const handleRevertCheckpoint = async (toolCallId: string) => {
    try {
      const updated = await api.revertCheckpoint(toolCallId)
      setCheckpoints((prev) =>
        prev.map((c) => (c.tool_call_id === toolCallId ? updated : c)),
      )
    } catch (e) {
      setStreamError(e instanceof Error ? e.message : '파일 되돌리기 실패')
    }
  }

  const handleCompact = async () => {
    if (!activeSessionId || isStreaming || compacting) return
    setCompacting(true)
    setStreamError(null)
    try {
      const res = await api.compactSession(activeSessionId, 4)
      const refreshed = await api.listMessages(activeSessionId)
      setMessages(refreshed)
      setSessions((prev) =>
        prev.map((s) =>
          s.id === activeSessionId
            ? { ...s, prompt_tokens: res.estimated_tokens, completion_tokens: 0 }
            : s,
        ),
      )
    } catch (e) {
      setStreamError(e instanceof Error ? e.message : '대화 압축 실패')
    } finally {
      setCompacting(false)
    }
  }

  const slashQuery = useMemo(() => {
    const m = input.match(/^\/([a-zA-Z0-9_:-]*)$/)
    return m ? m[1].toLowerCase() : null
  }, [input])

  const matchingPresets = useMemo(() => {
    if (slashQuery === null) return []
    return presets.filter(
      (p) =>
        p.command.toLowerCase().includes(slashQuery) ||
        p.title.toLowerCase().includes(slashQuery),
    )
  }, [presets, slashQuery])

  const matchingMcpPrompts = useMemo(() => {
    if (slashQuery === null) return []
    return mcpPrompts.filter(
      (p) =>
        `${p.server_name}:${p.name}`.toLowerCase().includes(slashQuery) ||
        p.description.toLowerCase().includes(slashQuery),
    )
  }, [mcpPrompts, slashQuery])

  const applyMcpPrompt = async (prompt: McpPromptSummary) => {
    try {
      const res = await api.renderMcpPrompt(prompt.server_id, prompt.name)
      setInput(res.text)
    } catch (e) {
      setStreamError(e instanceof Error ? e.message : 'MCP 프롬프트 로드 실패')
    }
  }

  const activeSession = sessions.find((s) => s.id === activeSessionId)
  const mcpConnectedCount = mcpServers.filter((s) => s.connected).length

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-zinc-950 text-zinc-100">
      <Sidebar
        sessions={sessions}
        activeSessionId={activeSessionId}
        searchQuery={searchQuery}
        currentModel={settings.model}
        mcpConnectedCount={mcpConnectedCount}
        onSearchChange={setSearchQuery}
        onSelectSession={(id) => {
          if (!isStreaming) setActiveSessionId(id)
        }}
        onNewSession={handleNewSession}
        onRenameSession={handleRenameSession}
        onDeleteSession={handleDeleteSession}
        onOpenSettings={() => setSettingsOpen(true)}
        onOpenMcp={() => setMcpOpen(true)}
      />

      <main
        className="flex-1 flex flex-col min-w-0 relative"
        onDragOver={(e) => {
          e.preventDefault()
          if (!isDragging) setIsDragging(true)
        }}
        onDragLeave={(e) => {
          if (e.currentTarget === e.target) setIsDragging(false)
        }}
        onDrop={async (e) => {
          e.preventDefault()
          setIsDragging(false)
          if (e.dataTransfer.files?.length) {
            await readFilesAsAttachments(e.dataTransfer.files)
          }
        }}
      >
        {isDragging && (
          <div className="absolute inset-0 z-40 bg-violet-950/70 backdrop-blur-xs border-2 border-dashed border-violet-400 flex items-center justify-center pointer-events-none">
            <div className="text-sm font-medium text-violet-200">
              파일 또는 이미지를 여기에 놓아 첨부하세요
            </div>
          </div>
        )}
        {/* Top bar */}
        <header className="h-13 px-5 border-b border-zinc-800/80 flex items-center justify-between bg-zinc-950/80 backdrop-blur-xs shrink-0">
          <div className="flex items-center gap-2 min-w-0">
            <h1 className="text-sm font-medium text-zinc-200 truncate">
              {activeSession?.title ?? '새 대화'}
            </h1>
            {activeSession && (
              <button
                type="button"
                disabled={isStreaming}
                onClick={() => setSessionPromptOpen(true)}
                title={
                  activeSession.system_prompt?.trim()
                    ? '세션 전용 시스템 프롬프트 사용 중 — 클릭해 편집'
                    : '세션별 시스템 프롬프트 설정'
                }
                className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded border text-[11px] transition-colors cursor-pointer shrink-0 disabled:opacity-40 ${
                  activeSession.system_prompt?.trim()
                    ? 'border-violet-500/50 bg-violet-950/40 text-violet-300'
                    : 'border-zinc-800 bg-zinc-900 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200'
                }`}
              >
                <SlidersHorizontal className="w-3 h-3" />
                <span className="hidden md:inline">
                  {activeSession.system_prompt?.trim() ? '전용 프롬프트' : '프롬프트'}
                </span>
              </button>
            )}
            {activeSession && messages.length > 0 && (
              <div className="hidden sm:inline-flex items-center gap-1">
                <a
                  href={api.exportSessionUrl(activeSession.id, 'markdown')}
                  download
                  title="Markdown으로 내보내기"
                  className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-[11px] text-zinc-400 hover:text-zinc-200"
                >
                  <Download className="w-3 h-3" /> MD
                </a>
                <a
                  href={api.exportSessionUrl(activeSession.id, 'json')}
                  download
                  title="JSON으로 내보내기"
                  className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-[11px] text-zinc-400 hover:text-zinc-200"
                >
                  JSON
                </a>
              </div>
            )}
          </div>
          <div className="flex items-center gap-2 text-xs text-zinc-400">
            {activeSession && (activeSession.prompt_tokens > 0 || messages.length >= 4) && (
              <div className="hidden md:inline-flex items-center gap-1 rounded-md bg-zinc-900 border border-zinc-800 px-2 py-0.5 text-[11px] text-zinc-400">
                <span className="font-mono">
                  {(activeSession.prompt_tokens + activeSession.completion_tokens).toLocaleString()} tok
                </span>
                {messages.length > 4 && (
                  <button
                    type="button"
                    disabled={isStreaming || compacting}
                    onClick={handleCompact}
                    title="오래된 대화를 요약해 컨텍스트 압축"
                    className="ml-1 inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-zinc-800 hover:bg-zinc-700 text-zinc-200 disabled:opacity-40 cursor-pointer"
                  >
                    {compacting ? (
                      <Loader2 className="w-3 h-3 animate-spin" />
                    ) : (
                      <Minimize2 className="w-3 h-3" />
                    )}
                    압축
                  </button>
                )}
              </div>
            )}
            {profiles.length > 0 && (
              <select
                value={settings.active_profile_id ?? ''}
                disabled={isStreaming}
                onChange={(e) => handleQuickProfileChange(e.target.value)}
                title="프로바이더 프로필 전환"
                className="px-2 py-1 rounded-md bg-zinc-900 border border-zinc-800 text-[11px] text-zinc-200 focus:outline-none focus:border-violet-500 disabled:opacity-50"
              >
                {!settings.active_profile_id && <option value="">커스텀</option>}
                {profiles.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            )}
            <div className="inline-flex items-center gap-1 rounded-md bg-zinc-900 border border-zinc-800 px-1.5 py-0.5">
              {availableModels.length > 0 ? (
                <select
                  value={settings.model}
                  disabled={isStreaming}
                  onChange={(e) => handleQuickModelChange(e.target.value)}
                  title="모델 전환"
                  className="bg-transparent font-mono text-[11px] text-zinc-200 focus:outline-none py-0.5 pr-1 disabled:opacity-50"
                >
                  {!availableModels.includes(settings.model) && (
                    <option value={settings.model}>{settings.model}</option>
                  )}
                  {availableModels.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              ) : (
                <span className="font-mono text-[11px] text-zinc-300 px-1 py-0.5">
                  {settings.model}
                </span>
              )}
              <button
                type="button"
                disabled={loadingHeaderModels || isStreaming}
                onClick={loadHeaderModels}
                title="사용 가능한 모델 목록 불러오기"
                className="p-0.5 rounded hover:bg-zinc-800 text-zinc-400 hover:text-zinc-200 disabled:opacity-40 cursor-pointer"
              >
                <RefreshCw className={`w-3 h-3 ${loadingHeaderModels ? 'animate-spin' : ''}`} />
              </button>
            </div>
            <span className="hidden sm:inline-flex items-center gap-1 px-2 py-1 rounded-md bg-zinc-900 border border-zinc-800 text-[11px]">
              <ShieldCheck className="w-3.5 h-3.5 text-amber-400" />
              {settings.approval_mode === 'risky_only'
                ? '위험 도구 승인'
                : settings.approval_mode === 'always'
                  ? '모든 도구 승인'
                  : '자동 실행'}
            </span>
          </div>
        </header>

        {/* Chat timeline */}
        <div className="flex-1 overflow-y-auto px-4 sm:px-8 py-6">
          <div className="max-w-3xl mx-auto space-y-6">
            {messages.length === 0 && !draft && (
              <div className="py-16 text-center space-y-5">
                <div className="w-12 h-12 rounded-2xl bg-violet-600/20 border border-violet-500/30 flex items-center justify-center mx-auto">
                  <Sparkles className="w-6 h-6 text-violet-300" />
                </div>
                <div className="space-y-1.5">
                  <h2 className="text-lg font-semibold text-zinc-100">무엇을 도와드릴까요?</h2>
                  <p className="text-xs text-zinc-400">
                    로컬 파일 탐색·편집, 셸 명령, 웹 검색, MCP 도구를 함께 사용할 수 있습니다.
                  </p>
                </div>
                <div className="flex flex-wrap justify-center gap-2 pt-2">
                  {[
                    '현재 작업 디렉토리의 파일 구조를 알려줘',
                    '최신 Python FastAPI 릴리스 소식을 웹에서 검색해줘',
                    'hello.txt 파일을 만들고 인사말을 적어줘',
                  ].map((sample) => (
                    <button
                      key={sample}
                      type="button"
                      onClick={() => handleSend(sample)}
                      className="px-3 py-2 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-xs text-zinc-300 transition-colors cursor-pointer"
                    >
                      {sample}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {(() => {
              const lastAssistantId = [...messages]
                .reverse()
                .find((m) => m.role === 'assistant')?.id
              return messages.map((msg) => (
                <MessageBubble
                  key={msg.id}
                  message={msg}
                  toolResultsById={toolResultsById}
                  runningToolIds={runningToolIds}
                  liveToolOutputs={liveToolOutputs}
                  pendingApprovalsByToolId={pendingApprovalsByToolId}
                  checkpointsByToolId={checkpointsByToolId}
                  isLastAssistant={msg.id === lastAssistantId}
                  disabled={isStreaming}
                  onApprove={handleApprove}
                  onReject={handleReject}
                  onRevertCheckpoint={handleRevertCheckpoint}
                  onEditResend={handleEditResend}
                  onRegenerate={handleRegenerate}
                />
              ))
            })()}

            {draft && (
              <div className="flex items-start gap-3">
                <div className="w-8 h-8 rounded-full bg-violet-600/20 border border-violet-500/40 flex items-center justify-center shrink-0 mt-0.5">
                  <Bot className="w-4 h-4 text-violet-300 animate-pulse" />
                </div>
                <div className="flex-1 min-w-0">
                  {(draft.thinking || draft.isThinking) && (
                    <ThinkingBlock thinking={draft.thinking} isStreaming={draft.isThinking} />
                  )}
                  {draft.content ? (
                    <div className="markdown-body">
                      <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeHighlight]}>
                        {draft.content}
                      </ReactMarkdown>
                    </div>
                  ) : (
                    !draft.thinking && (
                      <div className="text-xs text-zinc-500 animate-pulse py-1.5">응답 생성 중...</div>
                    )
                  )}
                </div>
              </div>
            )}

            {sessionBusyRemote && !isStreaming && (
              <div className="rounded-lg border border-amber-500/40 bg-amber-950/25 px-4 py-2.5 text-xs text-amber-200 flex items-center justify-between gap-2">
                <span>백그라운드에서 진행 중인 응답 또는 승인 대기 상태가 복원되었습니다.</span>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => refreshActiveSession().catch(() => {})}
                    className="px-2 py-1 rounded bg-zinc-800 hover:bg-zinc-700 text-zinc-200 cursor-pointer"
                  >
                    상태 새로고침
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      await handleStop()
                      await refreshActiveSession().catch(() => {})
                    }}
                    className="px-2 py-1 rounded bg-rose-600/90 hover:bg-rose-500 text-white cursor-pointer"
                  >
                    중단
                  </button>
                </div>
              </div>
            )}

            {streamError && (
              <div className="rounded-lg border border-rose-500/40 bg-rose-950/30 px-4 py-3 text-xs text-rose-300">
                오류: {streamError}
              </div>
            )}

            <div ref={bottomRef} />
          </div>
        </div>

        {/* Composer */}
        <div className="px-4 sm:px-8 pb-5 pt-2 bg-gradient-to-t from-zinc-950 via-zinc-950 to-transparent shrink-0">
          <div className="max-w-3xl mx-auto relative">
            {(matchingPresets.length > 0 || matchingMcpPrompts.length > 0) && !isStreaming && (
              <div className="absolute bottom-full mb-2 left-0 right-0 rounded-xl border border-zinc-800 bg-zinc-900 shadow-xl overflow-hidden z-20 max-h-64 overflow-y-auto">
                <div className="px-3 py-1.5 text-[11px] text-zinc-500 border-b border-zinc-800">
                  프롬프트 프리셋 & MCP Prompts (클릭 또는 Tab으로 적용)
                </div>
                {matchingPresets.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    onClick={() => setInput(preset.content)}
                    className="w-full text-left px-3 py-2 hover:bg-zinc-800 flex items-baseline gap-2 text-xs transition-colors cursor-pointer"
                  >
                    <span className="font-mono text-violet-300 shrink-0">/{preset.command}</span>
                    <span className="text-zinc-200 font-medium shrink-0">{preset.title}</span>
                    <span className="text-zinc-500 truncate">{preset.content}</span>
                  </button>
                ))}
                {matchingMcpPrompts.map((mp) => (
                  <button
                    key={`${mp.server_id}:${mp.name}`}
                    type="button"
                    onClick={() => applyMcpPrompt(mp)}
                    className="w-full text-left px-3 py-2 hover:bg-zinc-800 flex items-baseline gap-2 text-xs transition-colors cursor-pointer"
                  >
                    <span className="font-mono text-emerald-300 shrink-0">
                      /{mp.server_name}:{mp.name}
                    </span>
                    <span className="text-zinc-400 text-[11px] shrink-0">[MCP]</span>
                    <span className="text-zinc-500 truncate">{mp.description}</span>
                  </button>
                ))}
              </div>
            )}
            {attachments.length > 0 && (
              <div className="mb-2 flex flex-wrap gap-2">
                {attachments.map((att, idx) => (
                  <div
                    key={idx}
                    className="relative inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1 text-xs text-zinc-200"
                  >
                    {att.kind === 'image' ? (
                      <img
                        src={att.content}
                        alt={att.name}
                        className="w-8 h-8 rounded object-cover"
                      />
                    ) : (
                      <FileText className="w-3.5 h-3.5 text-sky-400" />
                    )}
                    <span className="max-w-[140px] truncate font-mono text-[11px]">{att.name}</span>
                    <button
                      type="button"
                      onClick={() => setAttachments((prev) => prev.filter((_, i) => i !== idx))}
                      className="p-0.5 rounded hover:bg-zinc-800 text-zinc-400 hover:text-zinc-100 cursor-pointer"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </div>
                ))}
              </div>
            )}
            <div className="flex items-end gap-2 rounded-2xl border border-zinc-800 bg-zinc-900/90 px-3.5 py-2.5 focus-within:border-violet-500/70 transition-colors">
              <input
                ref={fileInputRef}
                type="file"
                multiple
                className="hidden"
                onChange={async (e) => {
                  if (e.target.files?.length) {
                    await readFilesAsAttachments(e.target.files)
                    e.target.value = ''
                  }
                }}
              />
              <button
                type="button"
                disabled={isStreaming}
                onClick={() => fileInputRef.current?.click()}
                title="파일 또는 이미지 첨부"
                className="p-1.5 rounded-lg hover:bg-zinc-800 text-zinc-400 hover:text-zinc-200 disabled:opacity-40 cursor-pointer shrink-0"
              >
                <Paperclip className="w-4 h-4" />
              </button>
              <textarea
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onPaste={async (e) => {
                  const files = Array.from(e.clipboardData.files || [])
                  if (files.length > 0) {
                    e.preventDefault()
                    await readFilesAsAttachments(files)
                  }
                }}
                onKeyDown={(e) => {
                  if (matchingPresets.length > 0 && e.key === 'Tab') {
                    e.preventDefault()
                    setInput(matchingPresets[0].content)
                    return
                  }
                  if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                    e.preventDefault()
                    if (matchingPresets.length > 0 && slashQuery !== null) {
                      setInput(matchingPresets[0].content)
                      return
                    }
                    handleSend()
                  }
                }}
                placeholder="메시지를 입력하세요... (파일 드래그·이미지 붙여넣기·/명령어 지원)"
                disabled={isStreaming}
                className="flex-1 bg-transparent resize-none text-sm text-zinc-100 placeholder-zinc-500 focus:outline-none max-h-40 py-1"
              />
              <button
                type="button"
                disabled={isStreaming}
                onClick={() => {
                  setEnableThinking((prev) => {
                    const next = !prev
                    try {
                      localStorage.setItem('hearth_enable_thinking', String(next))
                    } catch {
                      // ignore storage error
                    }
                    return next
                  })
                }}
                title={enableThinking ? '추론(Thinking) 모드 켜짐 — 클릭해 끄기' : '추론(Thinking) 모드 꺼짐 — 클릭해 켜기'}
                className={`inline-flex items-center gap-1 px-2 py-1.5 rounded-lg border text-[11px] font-medium transition-colors cursor-pointer shrink-0 disabled:opacity-40 ${
                  enableThinking
                    ? 'border-violet-500/50 bg-violet-950/40 text-violet-300'
                    : 'border-zinc-800 bg-zinc-950 text-zinc-500 hover:text-zinc-300'
                }`}
              >
                <Brain className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">{enableThinking ? 'Think ON' : 'Think OFF'}</span>
              </button>
              {isStreaming ? (
                <button
                  type="button"
                  onClick={handleStop}
                  className="p-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white transition-colors cursor-pointer shrink-0"
                  title="생성 중단"
                >
                  <Square className="w-4 h-4 fill-current" />
                </button>
              ) : (
                <button
                  type="button"
                  disabled={!input.trim() && attachments.length === 0}
                  onClick={() => handleSend()}
                  className="p-2 rounded-xl bg-violet-600 hover:bg-violet-500 disabled:opacity-40 text-white transition-colors cursor-pointer shrink-0"
                  title="전송"
                >
                  <Send className="w-4 h-4" />
                </button>
              )}
            </div>
          </div>
        </div>
      </main>

      <SettingsModal
        open={settingsOpen}
        settings={settings}
        profiles={profiles}
        presets={presets}
        tools={tools}
        onClose={() => setSettingsOpen(false)}
        onSaved={(updated) => {
          setSettings(updated)
          refreshMetadata()
        }}
        onProfilesChanged={refreshMetadata}
      />

      <McpModal
        open={mcpOpen}
        servers={mcpServers}
        onClose={() => setMcpOpen(false)}
        onChanged={refreshMetadata}
      />

      <SessionPromptModal
        open={sessionPromptOpen}
        session={activeSession ?? null}
        globalSystemPrompt={settings.system_prompt}
        onClose={() => setSessionPromptOpen(false)}
        onUpdated={(updated) => {
          setSessions((prev) => prev.map((s) => (s.id === updated.id ? updated : s)))
        }}
      />
    </div>
  )
}

export default App
