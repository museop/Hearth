import { useState } from 'react'
import { CheckCircle2, Loader2, Plug, Plus, RefreshCw, Trash2, X, XCircle } from 'lucide-react'
import { api } from '../api/client'
import type { McpServer, McpTransport } from '../types'

interface McpModalProps {
  open: boolean
  servers: McpServer[]
  onClose: () => void
  onChanged: () => Promise<void>
}

export function McpModal({ open, servers, onClose, onChanged }: McpModalProps) {
  const [name, setName] = useState('')
  const [transport, setTransport] = useState<McpTransport>('stdio')
  const [command, setCommand] = useState('')
  const [argsText, setArgsText] = useState('')
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (!open) return null

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const args = argsText
        .trim()
        .split(/\s+/)
        .filter(Boolean)
      await api.addMcpServer({
        name: name.trim(),
        transport,
        command: transport === 'stdio' ? command.trim() : '',
        args: transport === 'stdio' ? args : [],
        url: transport !== 'stdio' ? url.trim() : '',
        enabled: true,
      })
      setName('')
      setCommand('')
      setArgsText('')
      setUrl('')
      await onChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'MCP 서버 추가 실패')
    } finally {
      setBusy(false)
    }
  }

  const handleDelete = async (id: string) => {
    setBusy(true)
    try {
      await api.deleteMcpServer(id)
      await onChanged()
    } finally {
      setBusy(false)
    }
  }

  const handleReconnect = async (id: string) => {
    setBusy(true)
    try {
      await api.reconnectMcpServer(id)
      await onChanged()
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="w-full max-w-2xl rounded-xl border border-zinc-800 bg-zinc-950 shadow-2xl max-h-[90vh] flex flex-col">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-zinc-800">
          <div className="flex items-center gap-2">
            <Plug className="w-4 h-4 text-emerald-400" />
            <h2 className="text-sm font-semibold text-zinc-100">MCP 서버 관리</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded hover:bg-zinc-800 text-zinc-400 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-5 overflow-y-auto text-sm">
          {/* Existing servers */}
          <div className="space-y-2">
            <div className="text-xs font-medium text-zinc-400">등록된 서버 ({servers.length})</div>
            {servers.length === 0 ? (
              <div className="rounded-lg border border-dashed border-zinc-800 p-4 text-center text-xs text-zinc-500">
                등록된 MCP 서버가 없습니다. 아래에서 stdio 또는 HTTP/SSE MCP 서버를 추가하세요.
              </div>
            ) : (
              servers.map((srv) => (
                <div
                  key={srv.id}
                  className="rounded-lg border border-zinc-800 bg-zinc-900/70 p-3 space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      {srv.connected ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                      ) : (
                        <XCircle className="w-4 h-4 text-rose-400 shrink-0" />
                      )}
                      <span className="font-mono font-medium text-zinc-100 text-xs">{srv.name}</span>
                      <span className="px-1.5 py-0.5 rounded bg-zinc-800 text-[10px] uppercase text-zinc-400">
                        {srv.transport}
                      </span>
                    </div>
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handleReconnect(srv.id)}
                        className="p-1.5 rounded hover:bg-zinc-800 text-zinc-400 hover:text-zinc-200 cursor-pointer"
                        title="재연결"
                      >
                        <RefreshCw className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handleDelete(srv.id)}
                        className="p-1.5 rounded hover:bg-rose-900/50 text-zinc-400 hover:text-rose-300 cursor-pointer"
                        title="삭제"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                  <div className="text-[11px] font-mono text-zinc-500 truncate">
                    {srv.transport === 'stdio'
                      ? `${srv.command} ${srv.args.join(' ')}`
                      : srv.url}
                  </div>
                  {srv.error && (
                    <div className="text-[11px] text-rose-400 bg-rose-950/40 px-2 py-1 rounded">
                      {srv.error}
                    </div>
                  )}
                  {srv.tools.length > 0 && (
                    <div className="flex flex-wrap gap-1 pt-1">
                      {srv.tools.map((t) => (
                        <span
                          key={t.name}
                          title={t.description}
                          className="px-1.5 py-0.5 rounded bg-emerald-950/40 border border-emerald-500/30 text-[11px] font-mono text-emerald-300"
                        >
                          {t.original_name}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>

          {/* Add server form */}
          <form onSubmit={handleAdd} className="space-y-3 pt-2 border-t border-zinc-800">
            <div className="text-xs font-medium text-zinc-300">새 MCP 서버 추가</div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-zinc-400 mb-1">이름 (영문/숫자/_/-)</label>
                <input
                  required
                  pattern="^[a-zA-Z0-9_-]+$"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="예: filesystem"
                  className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs font-mono focus:outline-none focus:border-emerald-500"
                />
              </div>
              <div>
                <label className="block text-xs text-zinc-400 mb-1">Transport</label>
                <select
                  value={transport}
                  onChange={(e) => setTransport(e.target.value as McpTransport)}
                  className="w-full px-2.5 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs focus:outline-none"
                >
                  <option value="stdio">stdio (로컬 프로세스)</option>
                  <option value="http">Streamable HTTP</option>
                  <option value="sse">SSE</option>
                </select>
              </div>
            </div>

            {transport === 'stdio' ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-zinc-400 mb-1">Command</label>
                  <input
                    required
                    value={command}
                    onChange={(e) => setCommand(e.target.value)}
                    placeholder="예: npx 또는 uvx"
                    className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs font-mono focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs text-zinc-400 mb-1">Args (공백 구분)</label>
                  <input
                    value={argsText}
                    onChange={(e) => setArgsText(e.target.value)}
                    placeholder="예: -y @modelcontextprotocol/server-time"
                    className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs font-mono focus:outline-none"
                  />
                </div>
              </div>
            ) : (
              <div>
                <label className="block text-xs text-zinc-400 mb-1">Server URL</label>
                <input
                  required
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                  placeholder="예: http://127.0.0.1:8080/mcp"
                  className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs font-mono focus:outline-none"
                />
              </div>
            )}

            {error && (
              <div className="px-3 py-2 rounded-lg bg-rose-950/50 border border-rose-500/40 text-xs text-rose-300">
                {error}
              </div>
            )}

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={busy}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-xs font-medium text-white cursor-pointer"
              >
                {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />}
                추가 및 연결
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  )
}
