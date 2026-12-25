import { useState } from 'react'
import { Brain, ChevronDown, ChevronRight } from 'lucide-react'

interface ThinkingBlockProps {
  thinking: string
  isStreaming?: boolean
}

export function ThinkingBlock({ thinking, isStreaming = false }: ThinkingBlockProps) {
  const [open, setOpen] = useState(isStreaming)

  if (!thinking.trim() && !isStreaming) return null

  return (
    <div className="mb-3 rounded-lg border border-zinc-800 bg-zinc-900/70 overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center gap-2 px-3 py-2 text-xs font-medium text-zinc-400 hover:text-zinc-200 hover:bg-zinc-800/60 transition-colors cursor-pointer"
      >
        <Brain className={`w-3.5 h-3.5 text-violet-400 ${isStreaming ? 'animate-pulse' : ''}`} />
        <span>{isStreaming ? '추론 중...' : '추론 과정'}</span>
        <span className="text-[11px] text-zinc-500">({thinking.length.toLocaleString()}자)</span>
        <span className="ml-auto">
          {open ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
        </span>
      </button>
      {open && (
        <div className="px-3 pb-3 pt-1 text-xs leading-relaxed text-zinc-400 whitespace-pre-wrap border-t border-zinc-800/80 max-h-72 overflow-y-auto font-mono">
          {thinking}
        </div>
      )}
    </div>
  )
}
