import { useEffect, useState } from 'react'
import { Loader2, RefreshCw, Save, Wrench, X } from 'lucide-react'
import { api } from '../api/client'
import type { ApprovalMode, Settings, ToolInfo } from '../types'

interface SettingsModalProps {
  open: boolean
  settings: Settings
  tools: ToolInfo[]
  onClose: () => void
  onSaved: (updated: Settings) => void
}

export function SettingsModal({ open, settings, tools, onClose, onSaved }: SettingsModalProps) {
  const [form, setForm] = useState<Settings>(settings)
  const [models, setModels] = useState<string[]>([])
  const [loadingModels, setLoadingModels] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (open) {
      setForm(settings)
      setError(null)
    }
  }, [open, settings])

  if (!open) return null

  const fetchModels = async () => {
    setLoadingModels(true)
    setError(null)
    try {
      const res = await api.listModels(form.base_url, form.api_key)
      setModels(res.models)
      if (res.models.length > 0 && !res.models.includes(form.model)) {
        setForm((prev) => ({ ...prev, model: res.models[0] }))
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : '모델 목록 조회 실패')
    } finally {
      setLoadingModels(false)
    }
  }

  const handleSave = async () => {
    setSaving(true)
    setError(null)
    try {
      const updated = await api.updateSettings(form)
      onSaved(updated)
      onClose()
    } catch (e) {
      setError(e instanceof Error ? e.message : '설정 저장 실패')
    } finally {
      setSaving(false)
    }
  }

  const applyPreset = (preset: 'ollama' | 'openai' | 'openrouter') => {
    if (preset === 'ollama') {
      setForm((prev) => ({
        ...prev,
        base_url: 'http://127.0.0.1:11434/v1',
        api_key: 'ollama',
        model: 'qwen3:8b',
      }))
    } else if (preset === 'openai') {
      setForm((prev) => ({
        ...prev,
        base_url: 'https://api.openai.com/v1',
        api_key: '',
        model: 'gpt-4o-mini',
      }))
    } else {
      setForm((prev) => ({
        ...prev,
        base_url: 'https://openrouter.ai/api/v1',
        api_key: '',
        model: 'openai/gpt-4o-mini',
      }))
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="w-full max-w-2xl rounded-xl border border-zinc-800 bg-zinc-950 shadow-2xl max-h-[90vh] flex flex-col">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-zinc-800">
          <h2 className="text-sm font-semibold text-zinc-100">모델 & 에이전트 설정</h2>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded hover:bg-zinc-800 text-zinc-400 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4 overflow-y-auto text-sm">
          <div className="flex items-center gap-2">
            <span className="text-xs text-zinc-500">프리셋:</span>
            {(['ollama', 'openai', 'openrouter'] as const).map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => applyPreset(p)}
                className="px-2.5 py-1 rounded-md bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-xs text-zinc-300 cursor-pointer"
              >
                {p === 'ollama' ? 'Ollama (로컬)' : p === 'openai' ? 'OpenAI' : 'OpenRouter'}
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-zinc-400 mb-1">OpenAI 호환 Base URL</label>
              <input
                value={form.base_url}
                onChange={(e) => setForm({ ...form, base_url: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs font-mono focus:outline-none focus:border-violet-500"
              />
            </div>
            <div>
              <label className="block text-xs text-zinc-400 mb-1">API Key</label>
              <input
                type="password"
                value={form.api_key}
                onChange={(e) => setForm({ ...form, api_key: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs font-mono focus:outline-none focus:border-violet-500"
              />
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="text-xs text-zinc-400">모델 이름</label>
              <button
                type="button"
                onClick={fetchModels}
                disabled={loadingModels}
                className="inline-flex items-center gap-1 text-xs text-violet-400 hover:text-violet-300 cursor-pointer"
              >
                {loadingModels ? (
                  <Loader2 className="w-3 h-3 animate-spin" />
                ) : (
                  <RefreshCw className="w-3 h-3" />
                )}
                모델 목록 불러오기
              </button>
            </div>
            <div className="flex gap-2">
              <input
                value={form.model}
                onChange={(e) => setForm({ ...form, model: e.target.value })}
                className="flex-1 px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs font-mono focus:outline-none focus:border-violet-500"
              />
              {models.length > 0 && (
                <select
                  value={form.model}
                  onChange={(e) => setForm({ ...form, model: e.target.value })}
                  className="px-2.5 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs font-mono focus:outline-none"
                >
                  {models.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="md:col-span-2">
              <label className="block text-xs text-zinc-400 mb-1">작업 디렉토리 (workspace_dir)</label>
              <input
                value={form.workspace_dir}
                onChange={(e) => setForm({ ...form, workspace_dir: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs font-mono focus:outline-none focus:border-violet-500"
              />
            </div>
            <div>
              <label className="block text-xs text-zinc-400 mb-1">도구 실행 승인 정책</label>
              <select
                value={form.approval_mode}
                onChange={(e) => setForm({ ...form, approval_mode: e.target.value as ApprovalMode })}
                className="w-full px-2.5 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs focus:outline-none focus:border-violet-500"
              >
                <option value="risky_only">위험 도구만 승인 (권장)</option>
                <option value="always">모든 도구 승인</option>
                <option value="never">모두 자동 실행</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-zinc-400 mb-1">최대 에이전트 스텝 (1-50)</label>
              <input
                type="number"
                min={1}
                max={50}
                value={form.max_steps}
                onChange={(e) => setForm({ ...form, max_steps: Number(e.target.value) || 15 })}
                className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs text-zinc-400 mb-1">Temperature (0.0-2.0)</label>
              <input
                type="number"
                step={0.1}
                min={0}
                max={2}
                value={form.temperature}
                onChange={(e) => setForm({ ...form, temperature: Number(e.target.value) })}
                className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1">시스템 프롬프트</label>
            <textarea
              rows={4}
              value={form.system_prompt}
              onChange={(e) => setForm({ ...form, system_prompt: e.target.value })}
              className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs leading-relaxed focus:outline-none focus:border-violet-500"
            />
          </div>

          <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3">
            <div className="flex items-center gap-1.5 text-xs font-medium text-zinc-300 mb-2">
              <Wrench className="w-3.5 h-3.5 text-sky-400" />
              활성화된 도구 ({tools.length})
            </div>
            <div className="flex flex-wrap gap-1.5">
              {tools.map((t) => (
                <span
                  key={t.name}
                  title={t.description}
                  className={`px-2 py-0.5 rounded text-[11px] font-mono border ${
                    t.risk_level === 'risky'
                      ? 'border-amber-500/40 bg-amber-950/30 text-amber-300'
                      : 'border-zinc-700 bg-zinc-800 text-zinc-300'
                  }`}
                >
                  {t.name}
                </span>
              ))}
            </div>
          </div>

          {error && (
            <div className="px-3 py-2 rounded-lg bg-rose-950/50 border border-rose-500/40 text-xs text-rose-300">
              {error}
            </div>
          )}
        </div>

        <div className="flex justify-end gap-2 px-5 py-3 border-t border-zinc-800">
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
            onClick={handleSave}
            className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 disabled:opacity-50 text-xs font-medium text-white cursor-pointer"
          >
            {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
            저장
          </button>
        </div>
      </div>
    </div>
  )
}
