import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import { Bot, User } from 'lucide-react'
import type { Message, PendingApproval } from '../types'
import { ThinkingBlock } from './ThinkingBlock'
import { ToolCallCard } from './ToolCallCard'

interface MessageBubbleProps {
  message: Message
  toolResultsById: Map<string, Message>
  runningToolIds: Set<string>
  pendingApprovalsByToolId: Map<string, PendingApproval>
  onApprove: (approvalId: string) => void
  onReject: (approvalId: string, reason: string) => void
}

export function MessageBubble({
  message,
  toolResultsById,
  runningToolIds,
  pendingApprovalsByToolId,
  onApprove,
  onReject,
}: MessageBubbleProps) {
  if (message.role === 'tool' || message.role === 'system') {
    return null
  }

  if (message.role === 'user') {
    return (
      <div className="flex justify-end gap-3">
        <div className="max-w-[80%] rounded-2xl rounded-tr-sm bg-blue-600/90 text-white px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap shadow-sm">
          {message.content}
        </div>
        <div className="w-8 h-8 rounded-full bg-zinc-800 border border-zinc-700 flex items-center justify-center shrink-0 mt-0.5">
          <User className="w-4 h-4 text-zinc-300" />
        </div>
      </div>
    )
  }

  return (
    <div className="flex items-start gap-3">
      <div className="w-8 h-8 rounded-full bg-violet-600/20 border border-violet-500/40 flex items-center justify-center shrink-0 mt-0.5">
        <Bot className="w-4 h-4 text-violet-300" />
      </div>
      <div className="flex-1 min-w-0">
        {message.thinking && <ThinkingBlock thinking={message.thinking} />}

        {message.content && (
          <div className="markdown-body">
            <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeHighlight]}>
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
                pendingApproval={pendingApprovalsByToolId.get(tc.id)}
                onApprove={onApprove}
                onReject={onReject}
              />
            ))}
          </div>
        )}

        {message.status === 'cancelled' && (
          <div className="mt-1.5 text-xs text-zinc-500 italic">생성이 중단되었습니다.</div>
        )}
      </div>
    </div>
  )
}
