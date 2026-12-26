import { isValidElement, useState, type ReactNode } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import {
  Bot,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  FileText,
  Pencil,
  RotateCcw,
  User,
} from 'lucide-react'
import type { FileCheckpoint, Message, PendingApproval } from '../types'
import { ThinkingBlock } from './ThinkingBlock'
import { ToolCallCard } from './ToolCallCard'

function extractText(node: ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(extractText).join('')
  if (isValidElement<{ children?: ReactNode }>(node)) {
    return extractText(node.props.children)
  }
  return ''
}

function CodeBlock({ children }: { children?: ReactNode }) {
  const [copied, setCopied] = useState(false)

  const handleCopy = async () => {
    const text = extractText(children).replace(/\n$/, '')
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      // ignore clipboard errors
    }
  }

  return (
    <div className="relative group/code">
      <button
        type="button"
        onClick={handleCopy}
        className="absolute top-2 right-2 z-10 inline-flex items-center gap-1 px-2 py-1 rounded bg-zinc-800/90 hover:bg-zinc-700 border border-zinc-700 text-[11px] text-zinc-300 opacity-0 group-hover/code:opacity-100 focus:opacity-100 transition-opacity cursor-pointer"
        title="코드 복사"
      >
        {copied ? (
          <>
            <Check className="w-3 h-3 text-emerald-400" /> 복사됨
          </>
        ) : (
          <>
            <Copy className="w-3 h-3" /> 복사
          </>
        )}
      </button>
      <pre>{children}</pre>
    </div>
  )
}

interface MessageBubbleProps {
  message: Message
  toolResultsById: Map<string, Message>
  runningToolIds: Set<string>
  liveToolOutputs?: Record<string, string>
  pendingApprovalsByToolId: Map<string, PendingApproval>
  checkpointsByToolId?: Map<string, FileCheckpoint>
  isLastAssistant?: boolean
  disabled?: boolean
  onApprove: (approvalId: string, allowForSession?: boolean) => void
  onReject: (approvalId: string, reason: string) => void
  onRevertCheckpoint?: (toolCallId: string) => Promise<void> | void
  onEditResend?: (messageId: string, newContent: string) => void
  onRegenerate?: () => void
}

export function MessageBubble({
  message,
  toolResultsById,
  runningToolIds,
  liveToolOutputs,
  pendingApprovalsByToolId,
  checkpointsByToolId,
  isLastAssistant = false,
  disabled = false,
  onApprove,
  onReject,
  onRevertCheckpoint,
  onEditResend,
  onRegenerate,
}: MessageBubbleProps) {
  const [summaryOpen, setSummaryOpen] = useState(false)
  const [editing, setEditing] = useState(false)
  const [editDraft, setEditDraft] = useState(message.content)

  if (message.role === 'system' && message.status === 'compacted') {
    return (
      <div className="rounded-lg border border-zinc-800 bg-zinc-900/60 overflow-hidden text-xs">
        <button
          type="button"
          onClick={() => setSummaryOpen((v) => !v)}
          className="w-full flex items-center gap-2 px-3 py-2 text-zinc-400 hover:text-zinc-200 hover:bg-zinc-800/50 transition-colors cursor-pointer"
        >
          <FileText className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
          <span className="font-medium">이전 대화 요약 (압축됨)</span>
          <span className="ml-auto">
            {summaryOpen ? (
              <ChevronDown className="w-3.5 h-3.5" />
            ) : (
              <ChevronRight className="w-3.5 h-3.5" />
            )}
          </span>
        </button>
        {summaryOpen && (
          <div className="px-3.5 pb-3 pt-1 border-t border-zinc-800/80 text-zinc-300 whitespace-pre-wrap leading-relaxed">
            {message.content}
          </div>
        )}
      </div>
    )
  }

  if (message.role === 'tool' || message.role === 'system') {
    return null
  }

  if (message.role === 'user') {
    const handleSubmitEdit = () => {
      const trimmed = editDraft.trim()
      if (!trimmed) return
      setEditing(false)
      onEditResend?.(message.id, trimmed)
    }

    return (
      <div className="group flex justify-end gap-3">
        <div className="max-w-[80%] flex flex-col items-end gap-1">
          {editing ? (
            <div className="w-full min-w-[320px] rounded-xl border border-violet-500/60 bg-zinc-900 p-2.5 space-y-2">
              <textarea
                rows={3}
                autoFocus
                value={editDraft}
                onChange={(e) => setEditDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
                    e.preventDefault()
                    handleSubmitEdit()
                  } else if (e.key === 'Escape') {
                    setEditing(false)
                    setEditDraft(message.content)
                  }
                }}
                className="w-full bg-zinc-950 border border-zinc-800 rounded-lg px-2.5 py-2 text-sm text-zinc-100 focus:outline-none focus:border-violet-500 resize-y"
              />
              <div className="flex justify-end gap-1.5 text-xs">
                <button
                  type="button"
                  onClick={() => {
                    setEditing(false)
                    setEditDraft(message.content)
                  }}
                  className="px-2.5 py-1 rounded bg-zinc-800 hover:bg-zinc-700 text-zinc-300 cursor-pointer"
                >
                  취소
                </button>
                <button
                  type="button"
                  onClick={handleSubmitEdit}
                  className="px-3 py-1 rounded bg-violet-600 hover:bg-violet-500 text-white font-medium cursor-pointer"
                >
                  수정 후 재전송
                </button>
              </div>
            </div>
          ) : (
            <>
              <div className="rounded-2xl rounded-tr-sm bg-blue-600/90 text-white px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap shadow-sm space-y-2">
                {message.attachments && message.attachments.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {message.attachments.map((att, idx) =>
                      att.kind === 'image' ? (
                        <img
                          key={idx}
                          src={att.content}
                          alt={att.name}
                          className="max-h-48 max-w-full rounded-lg border border-white/20 object-contain"
                        />
                      ) : (
                        <span
                          key={idx}
                          className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-blue-700/70 text-xs font-mono"
                        >
                          <FileText className="w-3 h-3" /> {att.name}
                        </span>
                      ),
                    )}
                  </div>
                )}
                {message.content && <div>{message.content}</div>}
              </div>
              {!disabled && onEditResend && (
                <button
                  type="button"
                  onClick={() => {
                    setEditDraft(message.content)
                    setEditing(true)
                  }}
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] text-zinc-500 hover:text-zinc-200 hover:bg-zinc-900 opacity-0 group-hover:opacity-100 transition-opacity cursor-pointer"
                  title="프롬프트 수정 후 재전송"
                >
                  <Pencil className="w-3 h-3" /> 수정
                </button>
              )}
            </>
          )}
        </div>
        <div className="w-8 h-8 rounded-full bg-zinc-800 border border-zinc-700 flex items-center justify-center shrink-0 mt-0.5">
          <User className="w-4 h-4 text-zinc-300" />
        </div>
      </div>
    )
  }

  return (
    <div className="group flex items-start gap-3">
      <div className="w-8 h-8 rounded-full bg-violet-600/20 border border-violet-500/40 flex items-center justify-center shrink-0 mt-0.5">
        <Bot className="w-4 h-4 text-violet-300" />
      </div>
      <div className="flex-1 min-w-0">
        {message.thinking && <ThinkingBlock thinking={message.thinking} />}

        {message.content && (
          <div className="markdown-body">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              rehypePlugins={[rehypeHighlight]}
              components={{ pre: CodeBlock }}
            >
              {message.content}
            </ReactMarkdown>
          </div>
        )}

        {message.tool_calls.length > 0 && (
          <div className="mt-2 space-y-1.5">
            {message.tool_calls.map((tc) => (
              <ToolCallCard
                key={tc.id}
                toolCall={tc}
                resultMessage={toolResultsById.get(tc.id)}
                isRunning={runningToolIds.has(tc.id)}
                liveOutput={liveToolOutputs?.[tc.id]}
                pendingApproval={pendingApprovalsByToolId.get(tc.id)}
                checkpoint={checkpointsByToolId?.get(tc.id)}
                onApprove={onApprove}
                onReject={onReject}
                onRevert={onRevertCheckpoint}
              />
            ))}
          </div>
        )}

        {message.status === 'cancelled' && (
          <div className="mt-1.5 text-xs text-zinc-500 italic">생성이 중단되었습니다.</div>
        )}

        {isLastAssistant && !disabled && onRegenerate && (
          <div className="mt-2 flex items-center gap-1">
            <button
              type="button"
              onClick={onRegenerate}
              className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] text-zinc-500 hover:text-zinc-200 hover:bg-zinc-900 transition-colors cursor-pointer"
              title="마지막 응답 재생성"
            >
              <RotateCcw className="w-3 h-3" /> 재생성
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
