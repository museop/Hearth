import { useState } from 'react'
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Loader2,
  ShieldAlert,
  Undo2,
  Wrench,
  X,
  XCircle,
} from 'lucide-react'
import type { FileCheckpoint, Message, PendingApproval, ToolCallData } from '../types'

interface ToolCallCardProps {
  toolCall: ToolCallData
  resultMessage?: Message
  isRunning?: boolean
  liveOutput?: string
  pendingApproval?: PendingApproval
  checkpoint?: FileCheckpoint
  onApprove?: (approvalId: string, allowForSession?: boolean) => void
  onReject?: (approvalId: string, reason: string) => void
  onRevert?: (toolCallId: string) => Promise<void> | void
}

export function ToolCallCard({
  toolCall,
  resultMessage,
  isRunning = false,
  liveOutput = '',
  pendingApproval,
  checkpoint,
  onApprove,
  onReject,
  onRevert,
}: ToolCallCardProps) {
  const [expanded, setExpanded] = useState(Boolean(pendingApproval))
  const [rejectReason, setRejectReason] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [reverting, setReverting] = useState(false)

  const formattedArgs =
    typeof toolCall.arguments === 'string'
      ? toolCall.arguments
      : JSON.stringify(toolCall.arguments, null, 2)

  const status = pendingApproval
    ? 'approval'
    : isRunning
      ? 'running'
      : resultMessage?.status ?? 'done'

  const handleDecision = async (approved: boolean, allowForSession = false) => {
    if (!pendingApproval || submitting) return
    setSubmitting(true)
    try {
      if (approved) {
        onApprove?.(pendingApproval.approval_id, allowForSession)
      } else {
        onReject?.(pendingApproval.approval_id, rejectReason.trim())
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className={`my-2 rounded-lg border text-xs overflow-hidden ${
        status === 'approval'
          ? 'border-amber-500/60 bg-amber-950/20'
          : status === 'rejected'
            ? 'border-rose-500/40 bg-rose-950/15'
            : status === 'error'
              ? 'border-red-500/40 bg-red-950/15'
              : 'border-zinc-800 bg-zinc-900/80'
      }`}
    >
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="w-full flex items-center gap-2 px-3 py-2 hover:bg-zinc-800/50 transition-colors cursor-pointer"
      >
        <Wrench className="w-3.5 h-3.5 text-sky-400 shrink-0" />
        <span className="font-mono font-medium text-zinc-200 truncate">{toolCall.name}</span>

        <span className="ml-auto flex items-center gap-1.5 shrink-0">
          {status === 'approval' && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300 font-medium">
              <ShieldAlert className="w-3 h-3" /> 승인 필요
            </span>
          )}
          {status === 'running' && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-sky-500/20 text-sky-300">
              <Loader2 className="w-3 h-3 animate-spin" /> 실행 중
            </span>
          )}
          {status === 'done' && (
            <span className="inline-flex items-center gap-1 text-emerald-400">
              <CheckCircle2 className="w-3.5 h-3.5" /> 완료
            </span>
          )}
          {status === 'rejected' && (
            <span className="inline-flex items-center gap-1 text-rose-400">
              <XCircle className="w-3.5 h-3.5" /> 거절됨
            </span>
          )}
          {status === 'error' && (
            <span className="inline-flex items-center gap-1 text-red-400">
              <AlertTriangle className="w-3.5 h-3.5" /> 오류
            </span>
          )}
          {expanded ? (
            <ChevronDown className="w-3.5 h-3.5 text-zinc-500" />
          ) : (
            <ChevronRight className="w-3.5 h-3.5 text-zinc-500" />
          )}
        </span>
      </button>

      {(expanded || status === 'approval' || (isRunning && Boolean(liveOutput))) && (
        <div className="px-3 pb-3 pt-1.5 space-y-2 border-t border-zinc-800/80">
          <div>
            <div className="text-[11px] uppercase tracking-wider text-zinc-500 mb-1">Arguments</div>
            <pre className="p-2 rounded bg-zinc-950 border border-zinc-800/80 text-zinc-300 overflow-x-auto max-h-48 font-mono text-[11px]">
              {formattedArgs}
            </pre>
          </div>

          {isRunning && liveOutput && (
            <div>
              <div className="text-[11px] uppercase tracking-wider text-sky-400 mb-1">Live Output</div>
              <pre className="p-2 rounded bg-zinc-950 border border-sky-500/30 text-zinc-200 overflow-x-auto max-h-60 whitespace-pre-wrap font-mono text-[11px]">
                {liveOutput}
              </pre>
            </div>
          )}

          {status === 'approval' && pendingApproval && (
            <div className="pt-1 space-y-2">
              {pendingApproval.diff_preview && (
                <div>
                  <div className="text-[11px] uppercase tracking-wider text-amber-400/90 mb-1">
                    Diff Preview
                  </div>
                  <pre className="p-2 rounded bg-zinc-950 border border-zinc-800 overflow-x-auto max-h-64 font-mono text-[11px] leading-relaxed">
                    {pendingApproval.diff_preview.split('\n').map((line, i) => (
                      <div
                        key={i}
                        className={
                          line.startsWith('+') && !line.startsWith('+++')
                            ? 'text-emerald-400 bg-emerald-950/30 px-1'
                            : line.startsWith('-') && !line.startsWith('---')
                              ? 'text-rose-400 bg-rose-950/30 px-1'
                              : line.startsWith('@@')
                                ? 'text-sky-400 px-1'
                                : 'text-zinc-400 px-1'
                        }
                      >
                        {line || ' '}
                      </div>
                    ))}
                  </pre>
                </div>
              )}
              <input
                type="text"
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                placeholder="거절 시 사유 (선택사항)"
                className="w-full px-2.5 py-1.5 rounded bg-zinc-950 border border-zinc-700 text-zinc-200 placeholder-zinc-500 focus:outline-none focus:border-amber-400"
              />
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => handleDecision(true, false)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-medium transition-colors cursor-pointer"
                >
                  <Check className="w-3.5 h-3.5" /> 승인 후 실행
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => handleDecision(true, true)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-white font-medium transition-colors cursor-pointer"
                >
                  <Check className="w-3.5 h-3.5" /> 이 세션에서 항상 허용
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => handleDecision(false, false)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-rose-600/90 hover:bg-rose-500 disabled:opacity-50 text-white font-medium transition-colors cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" /> 거절
                </button>
              </div>
            </div>
          )}

          {resultMessage && (
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <div className="text-[11px] uppercase tracking-wider text-zinc-500">Result</div>
                {checkpoint && status === 'done' && (
                  checkpoint.reverted ? (
                    <span className="inline-flex items-center gap-1 text-[11px] text-zinc-400">
                      <Undo2 className="w-3 h-3" /> 되돌림 완료
                    </span>
                  ) : (
                    <button
                      type="button"
                      disabled={reverting}
                      onClick={async () => {
                        if (!onRevert) return
                        setReverting(true)
                        try {
                          await onRevert(checkpoint.tool_call_id)
                        } finally {
                          setReverting(false)
                        }
                      }}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-zinc-800 hover:bg-zinc-700 border border-zinc-700 text-[11px] text-zinc-200 disabled:opacity-50 cursor-pointer"
                      title={checkpoint.existed ? '수정 전 원본 내용으로 복원' : '새로 생성된 파일 삭제'}
                    >
                      {reverting ? (
                        <Loader2 className="w-3 h-3 animate-spin" />
                      ) : (
                        <Undo2 className="w-3 h-3" />
                      )}
                      {checkpoint.existed ? '변경 되돌리기' : '파일 생성 취소'}
                    </button>
                  )
                )}
              </div>
              <pre className="p-2 rounded bg-zinc-950 border border-zinc-800/80 text-zinc-300 overflow-x-auto max-h-60 whitespace-pre-wrap font-mono text-[11px]">
                {resultMessage.content}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
