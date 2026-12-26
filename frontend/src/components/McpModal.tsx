import { useState } from 'react'
import {
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  Pencil,
  Plug,
  Plus,
  Power,
  RefreshCw,
  Save,
  Trash2,
  X,
  XCircle,
} from 'lucide-react'
import { api } from '../api/client'
import type { McpServer, McpTransport } from '../types'

interface KvPair {
  key: string
  value: string
}

function recordToPairs(rec: Record<string, string>): KvPair[] {
  return Object.entries(rec).map(([key, value]) => ({ key, value }))
}

function pairsToRecord(pairs: KvPair[]): Record<string, string> {
  const out: Record<string, string> = {}
  for (const p of pairs) {
    const k = p.key.trim()
    if (k) out[k] = p.value
  }
  return out
}

interface McpModalProps {
  open: boolean
  servers: McpServer[]
  onClose: () => void
  onChanged: () => Promise<void>
}

export function McpModal({ open, servers, onClose, onChanged }: McpModalProps) {
  const [editingId, setEditingId] = useState<string | null>(null)
  const [name, setName] = useState('')
  const [transport, setTransport] = useState<McpTransport>('stdio')
  const [command, setCommand] = useState('')
  const [argsText, setArgsText] = useState('')
  const [url, setUrl] = useState('')
  const [kvPairs, setKvPairs] = useState<KvPair[]>([])
  const [showSecrets, setShowSecrets] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (!open) return null

  const resetForm = () => {
    setEditingId(null)
    setName('')
    setTransport('stdio')
    setCommand('')
    setArgsText('')
    setUrl('')
    setKvPairs([])
    setShowSecrets(false)
    setError(null)
  }

  const startEdit = (srv: McpServer) => {
    setEditingId(srv.id)
    setName(srv.name)
    setTransport(srv.transport)
    setCommand(srv.command)
    setArgsText(srv.args.join(' '))
    setUrl(srv.url)
    setKvPairs(recordToPairs(srv.transport === 'stdio' ? srv.env : srv.headers))
    setError(null)
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const args = argsText.trim().split(/\s+/).filter(Boolean)
      const kvRecord = pairsToRecord(kvPairs)
      const payload = {
        name: name.trim(),
        transport,
        command: transport === 'stdio' ? command.trim() : '',
        args: transport === 'stdio' ? args : [],
        env: transport === 'stdio' ? kvRecord : {},
        url: transport !== 'stdio' ? url.trim() : '',
        headers: transport !== 'stdio' ? kvRecord : {},
        enabled: true,
      }
      if (editingId) {
        await api.updateMcpServer(editingId, payload)
      } else {
        await api.addMcpServer(payload)
      }
      resetForm()
      await onChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'MCP 서버 저장 실패')
    } finally {
      setBusy(false)
    }
  }

  const handleToggleEnabled = async (srv: McpServer) => {
    setBusy(true)
    setError(null)
    try {
      await api.updateMcpServer(srv.id, { enabled: !srv.enabled })
      await onChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : '상태 변경 실패')
    } finally {
      setBusy(false)
    }
  }

  const handleDelete = async (id: string) => {
    setBusy(true)
    try {
      await api.deleteMcpServer(id)
      if (editingId === id) resetForm()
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

  const kvLabel = transport === 'stdio' ? '환경변수 (env)' : 'HTTP 헤더 (headers)'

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
              servers.map((srv) => {
                const kvCount = Object.keys(srv.transport === 'stdio' ? srv.env : srv.headers).length
                return (
                  <div
                    key={srv.id}
                    className={`rounded-lg border p-3 space-y-2 ${
                      editingId === srv.id
                        ? 'border-emerald-500/60 bg-emerald-950/15'
                        : 'border-zinc-800 bg-zinc-900/70'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        {!srv.enabled ? (
                          <Power className="w-4 h-4 text-zinc-500 shrink-0" />
                        ) : srv.connected ? (
                          <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                        ) : (
                          <XCircle className="w-4 h-4 text-rose-400 shrink-0" />
                        )}
                        <span className="font-mono font-medium text-zinc-100 text-xs">{srv.name}</span>
                        <span className="px-1.5 py-0.5 rounded bg-zinc-800 text-[10px] uppercase text-zinc-400">
                          {srv.transport}
                        </span>
                        {!srv.enabled && (
                          <span className="px-1.5 py-0.5 rounded bg-zinc-800 text-[10px] text-zinc-500">
                            비활성
                          </span>
                        )}
                        {kvCount > 0 && (
                          <span className="px-1.5 py-0.5 rounded bg-zinc-800 text-[10px] text-zinc-400">
                            {srv.transport === 'stdio' ? `env ${kvCount}` : `headers ${kvCount}`}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleToggleEnabled(srv)}
                          className={`p-1.5 rounded hover:bg-zinc-800 cursor-pointer ${
                            srv.enabled ? 'text-emerald-400' : 'text-zinc-500'
                          }`}
                          title={srv.enabled ? '비활성화' : '활성화'}
                        >
                          <Power className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => startEdit(srv)}
                          className="p-1.5 rounded hover:bg-zinc-800 text-zinc-400 hover:text-zinc-200 cursor-pointer"
                          title="수정"
                        >
                          <Pencil className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          disabled={busy || !srv.enabled}
                          onClick={() => handleReconnect(srv.id)}
                          className="p-1.5 rounded hover:bg-zinc-800 text-zinc-400 hover:text-zinc-200 disabled:opacity-40 cursor-pointer"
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
                    {srv.prompts && srv.prompts.length > 0 && (
                      <div className="flex flex-wrap gap-1">
                        {srv.prompts.map((p) => (
                          <span
                            key={`${srv.id}-${p.name}`}
                            title={p.description}
                            className="px-1.5 py-0.5 rounded bg-violet-950/40 border border-violet-500/30 text-[11px] font-mono text-violet-300"
                          >
                            /{srv.name}:{p.name}
                          </span>
                        ))}
                      </div>
                    )}
                    {srv.resources && srv.resources.length > 0 && (
                      <div className="flex flex-wrap gap-1">
                        {srv.resources.map((r) => (
                          <span
                            key={r.uri}
                            title={r.uri}
                            className="px-1.5 py-0.5 rounded bg-sky-950/40 border border-sky-500/30 text-[11px] font-mono text-sky-300"
                          >
                            {r.name}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                )
              })
            )}
          </div>

          {/* Add / edit server form */}
          <form onSubmit={handleSubmit} className="space-y-3 pt-2 border-t border-zinc-800">
            <div className="flex items-center justify-between">
              <div className="text-xs font-medium text-zinc-300">
                {editingId ? 'MCP 서버 수정' : '새 MCP 서버 추가'}
              </div>
              {editingId && (
                <button
                  type="button"
                  onClick={resetForm}
                  className="text-xs text-zinc-400 hover:text-zinc-200 cursor-pointer"
                >
                  수정 취소
                </button>
              )}
            </div>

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

            {/* Key-Value editor for env / headers */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs text-zinc-400">{kvLabel}</span>
                <div className="flex items-center gap-2">
                  {kvPairs.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setShowSecrets((v) => !v)}
                      className="inline-flex items-center gap-1 text-[11px] text-zinc-400 hover:text-zinc-200 cursor-pointer"
                    >
                      {showSecrets ? <EyeOff className="w-3 h-3" /> : <Eye className="w-3 h-3" />}
                      {showSecrets ? '값 숨기기' : '값 표시'}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setKvPairs((prev) => [...prev, { key: '', value: '' }])}
                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-[11px] text-zinc-300 cursor-pointer"
                  >
                    <Plus className="w-3 h-3" /> 항목 추가
                  </button>
                </div>
              </div>
              {kvPairs.map((pair, idx) => (
                <div key={idx} className="flex items-center gap-2">
                  <input
                    value={pair.key}
                    onChange={(e) =>
                      setKvPairs((prev) =>
                        prev.map((p, i) => (i === idx ? { ...p, key: e.target.value } : p)),
                      )
                    }
                    placeholder={transport === 'stdio' ? 'KEY (예: GITHUB_TOKEN)' : 'Header (예: Authorization)'}
                    className="w-2/5 px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs font-mono focus:outline-none"
                  />
                  <input
                    type={showSecrets ? 'text' : 'password'}
                    value={pair.value}
                    onChange={(e) =>
                      setKvPairs((prev) =>
                        prev.map((p, i) => (i === idx ? { ...p, value: e.target.value } : p)),
                      )
                    }
                    placeholder="Value"
                    className="flex-1 px-2.5 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs font-mono focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setKvPairs((prev) => prev.filter((_, i) => i !== idx))}
                    className="p-1.5 rounded hover:bg-rose-900/50 text-zinc-500 hover:text-rose-300 cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>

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
                {busy ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : editingId ? (
                  <Save className="w-3.5 h-3.5" />
                ) : (
                  <Plus className="w-3.5 h-3.5" />
                )}
                {editingId ? '저장 및 재연결' : '추가 및 연결'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  )
}
