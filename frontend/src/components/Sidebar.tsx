import { useState } from 'react'
import {
  Bot,
  Check,
  MessageSquare,
  Pencil,
  Plug,
  Plus,
  Search,
  Settings as SettingsIcon,
  Trash2,
  X,
} from 'lucide-react'
import type { Session } from '../types'

interface SidebarProps {
  sessions: Session[]
  activeSessionId: string | null
  searchQuery: string
  currentModel: string
  mcpConnectedCount: number
  onSearchChange: (q: string) => void
  onSelectSession: (id: string) => void
  onNewSession: () => void
  onRenameSession: (id: string, title: string) => void
  onDeleteSession: (id: string) => void
  onOpenSettings: () => void
  onOpenMcp: () => void
}

export function Sidebar({
  sessions,
  activeSessionId,
  searchQuery,
  currentModel,
  mcpConnectedCount,
  onSearchChange,
  onSelectSession,
  onNewSession,
  onRenameSession,
  onDeleteSession,
  onOpenSettings,
  onOpenMcp,
}: SidebarProps) {
  const [editingId, setEditingId] = useState<string | null>(null)
  const [draftTitle, setDraftTitle] = useState('')

  const startEdit = (s: Session) => {
    setEditingId(s.id)
    setDraftTitle(s.title)
  }

  const commitEdit = () => {
    if (editingId && draftTitle.trim()) {
      onRenameSession(editingId, draftTitle.trim())
    }
    setEditingId(null)
  }

  return (
    <aside className="w-68 shrink-0 border-r border-zinc-800 bg-zinc-950 flex flex-col h-full">
      <div className="p-3 border-b border-zinc-800/80 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-violet-600/25 border border-violet-500/40 flex items-center justify-center">
            <Bot className="w-4 h-4 text-violet-300" />
          </div>
          <div>
            <div className="text-sm font-semibold text-zinc-100 leading-tight">Hearth</div>
            <div className="text-[11px] text-zinc-500 font-mono truncate max-w-[140px]">
              {currentModel}
            </div>
          </div>
        </div>
        <button
          type="button"
          onClick={onNewSession}
          title="새 대화"
          className="p-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-200 transition-colors cursor-pointer"
        >
          <Plus className="w-4 h-4" />
        </button>
      </div>

      <div className="px-2.5 pt-2">
        <div className="relative flex items-center">
          <Search className="w-3.5 h-3.5 text-zinc-500 absolute left-2.5 pointer-events-none" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="대화 검색..."
            className="w-full pl-8 pr-7 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-xs text-zinc-200 placeholder-zinc-500 focus:outline-none focus:border-violet-500"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => onSearchChange('')}
              className="absolute right-2 text-zinc-500 hover:text-zinc-300 cursor-pointer"
              title="검색 초기화"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-0.5">
        {sessions.length === 0 ? (
          <div className="px-3 py-6 text-center text-xs text-zinc-500">
            대화가 없습니다.
            <br />
            새 대화를 시작해 보세요.
          </div>
        ) : (
          sessions.map((s) => {
            const active = s.id === activeSessionId
            const isEditing = editingId === s.id
            return (
              <div
                key={s.id}
                onClick={() => !isEditing && onSelectSession(s.id)}
                className={`group flex items-center gap-2 px-2.5 py-2 rounded-lg text-sm cursor-pointer transition-colors ${
                  active
                    ? 'bg-zinc-800/90 text-zinc-100'
                    : 'text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200'
                }`}
              >
                <MessageSquare className="w-3.5 h-3.5 shrink-0 opacity-70" />
                {isEditing ? (
                  <div className="flex items-center gap-1 flex-1 min-w-0" onClick={(e) => e.stopPropagation()}>
                    <input
                      autoFocus
                      value={draftTitle}
                      onChange={(e) => setDraftTitle(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') commitEdit()
                        if (e.key === 'Escape') setEditingId(null)
                      }}
                      className="flex-1 min-w-0 bg-zinc-950 border border-zinc-700 rounded px-1.5 py-0.5 text-xs text-zinc-100 focus:outline-none"
                    />
                    <button type="button" onClick={commitEdit} className="text-emerald-400 cursor-pointer">
                      <Check className="w-3.5 h-3.5" />
                    </button>
                    <button type="button" onClick={() => setEditingId(null)} className="text-zinc-500 cursor-pointer">
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ) : (
                  <>
                    <span className="flex-1 truncate text-[13px]">{s.title}</span>
                    <div
                      className="hidden group-hover:flex items-center gap-1 shrink-0"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <button
                        type="button"
                        onClick={() => startEdit(s)}
                        className="p-1 rounded hover:bg-zinc-700 text-zinc-400 hover:text-zinc-200 cursor-pointer"
                        title="이름 변경"
                      >
                        <Pencil className="w-3 h-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => onDeleteSession(s.id)}
                        className="p-1 rounded hover:bg-rose-900/60 text-zinc-400 hover:text-rose-300 cursor-pointer"
                        title="삭제"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  </>
                )}
              </div>
            )
          })
        )}
      </div>

      <div className="p-2.5 border-t border-zinc-800/80 space-y-1">
        <button
          type="button"
          onClick={onOpenMcp}
          className="w-full flex items-center justify-between px-3 py-2 rounded-lg text-xs font-medium text-zinc-300 hover:bg-zinc-900 transition-colors cursor-pointer"
        >
          <span className="flex items-center gap-2">
            <Plug className="w-3.5 h-3.5 text-emerald-400" />
            MCP 서버
          </span>
          <span className="px-1.5 py-0.5 rounded bg-zinc-800 text-[11px] text-zinc-400">
            {mcpConnectedCount} 연결
          </span>
        </button>
        <button
          type="button"
          onClick={onOpenSettings}
          className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium text-zinc-300 hover:bg-zinc-900 transition-colors cursor-pointer"
        >
          <SettingsIcon className="w-3.5 h-3.5 text-zinc-400" />
          모델 & 에이전트 설정
        </button>
      </div>
    </aside>
  )
}
