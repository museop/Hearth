import { useEffect, useState } from 'react'
import { Loader2, RotateCcw, Save, SlidersHorizontal, X } from 'lucide-react'
import { api } from '../api/client'
import type { Session } from '../types'

interface SessionPromptModalProps {
  open: boolean
  session: Session | null
  globalSystemPrompt: string
  onClose: () => void
  onUpdated: (session: Session) => void
}

export function SessionPromptModal({
  open,
  session,
  globalSystemPrompt,
  onClose,
  onUpdated,
}: SessionPromptModalProps) {
  const [draft, setDraft] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (open && session) {
      setDraft(session.system_prompt ?? '')
      setError(null)
    }
  }, [open, session])

  if (!open || !session) return null

  const hasCustom = Boolean((session.system_prompt ?? '').trim())

  const savePrompt = async (value: string) => {
    setSaving(true)
    setError(null)
    try {
      const updated = await api.updateSession(session.id, { system_prompt: value })
      onUpdated(updated)
      onClose()
    } catch (e) {
      setError(e instanceof Error ? e.message : '시스템 프롬프트 저장 실패')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="w-full max-w-xl rounded-xl border border-zinc-800 bg-zinc-950 shadow-2xl flex flex-col">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-zinc-800">
          <div className="flex items-center gap-2 min-w-0">
            <SlidersHorizontal className="w-4 h-4 text-violet-400 shrink-0" />
            <h2 className="text-sm font-semibold text-zinc-100 truncate">
              세션 시스템 프롬프트 — {session.title}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded hover:bg-zinc-800 text-zinc-400 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-3 text-sm">
          <p className="text-xs text-zinc-400 leading-relaxed">
            이 세션에서만 적용할 시스템 프롬프트를 지정합니다. 비워 두면 전역 설정의 기본 시스템 프롬프트가 사용됩니다.
          </p>

          <textarea
            rows={7}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={globalSystemPrompt || '전역 시스템 프롬프트 사용 중'}
            className="w-full px-3 py-2.5 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs leading-relaxed placeholder-zinc-600 focus:outline-none focus:border-violet-500"
          />

          {error && (
            <div className="px-3 py-2 rounded-lg bg-rose-950/50 border border-rose-500/40 text-xs text-rose-300">
              {error}
            </div>
          )}
        </div>

        <div className="flex items-center justify-between gap-2 px-5 py-3 border-t border-zinc-800">
          <button
            type="button"
            disabled={saving || (!hasCustom && !draft.trim())}
            onClick={() => savePrompt('')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 disabled:opacity-40 text-xs text-zinc-300 cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            전역 기본값으로 초기화
          </button>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 text-xs text-zinc-300 cursor-pointer"
            >
              취소
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => savePrompt(draft)}
              className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 disabled:opacity-50 text-xs font-medium text-white cursor-pointer"
            >
              {saving ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Save className="w-3.5 h-3.5" />
              )}
              저장
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
