import { useEffect, useState } from 'react'
import { Check, Cpu, Database, Loader2, Plus, RefreshCw, Save, Trash2, Wrench, X } from 'lucide-react'
import { api } from '../api/client'
import type {
  ApprovalMode,
  OllamaStatus,
  PromptPreset,
  ProviderProfile,
  RagStatus,
  Settings,
  ToolInfo,
} from '../types'

interface SettingsModalProps {
  open: boolean
  settings: Settings
  profiles: ProviderProfile[]
  presets: PromptPreset[]
  tools: ToolInfo[]
  onClose: () => void
  onSaved: (updated: Settings) => void
  onProfilesChanged: () => Promise<void>
}

export function SettingsModal({
  open,
  settings,
  profiles,
  presets,
  tools,
  onClose,
  onSaved,
  onProfilesChanged,
}: SettingsModalProps) {
  const [form, setForm] = useState<Settings>(settings)
  const [models, setModels] = useState<string[]>([])
  const [loadingModels, setLoadingModels] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [newProfileName, setNewProfileName] = useState('')
  const [profileBusy, setProfileBusy] = useState(false)
  const [loadedInstFile, setLoadedInstFile] = useState<string | null>(null)
  const [ollamaStatus, setOllamaStatus] = useState<OllamaStatus | null>(null)
  const [ollamaBusy, setOllamaBusy] = useState(false)
  const [ragStatus, setRagStatus] = useState<RagStatus | null>(null)
  const [ragBusy, setRagBusy] = useState(false)

  const [presetCmd, setPresetCmd] = useState('')
  const [presetTitle, setPresetTitle] = useState('')
  const [presetContent, setPresetContent] = useState('')

  const refreshOllama = async () => {
    setOllamaBusy(true)
    try {
      const status = await api.getOllamaPs()
      setOllamaStatus(status)
    } catch {
      setOllamaStatus(null)
    } finally {
      setOllamaBusy(false)
    }
  }

  useEffect(() => {
    if (open) {
      setForm(settings)
      setError(null)
      setNewProfileName('')
      api
        .getWorkspaceInstructions()
        .then((res) => setLoadedInstFile(res.filename))
        .catch(() => setLoadedInstFile(null))
      api
        .getRagStatus()
        .then(setRagStatus)
        .catch(() => setRagStatus(null))
      refreshOllama()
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
      if (form.active_profile_id) {
        await api
          .updateProfile(form.active_profile_id, {
            base_url: form.base_url,
            api_key: form.api_key,
            default_model: form.model,
          })
          .catch(() => {})
      }
      await onProfilesChanged()
      onSaved(updated)
      onClose()
    } catch (e) {
      setError(e instanceof Error ? e.message : '설정 저장 실패')
    } finally {
      setSaving(false)
    }
  }

  const handleSaveAsProfile = async () => {
    const name = newProfileName.trim()
    if (!name) return
    setProfileBusy(true)
    setError(null)
    try {
      const created = await api.createProfile({
        name,
        base_url: form.base_url.trim(),
        api_key: form.api_key,
        default_model: form.model.trim(),
      })
      const activated = await api.activateProfile(created.id)
      setForm(activated)
      setNewProfileName('')
      await onProfilesChanged()
      onSaved(activated)
    } catch (e) {
      setError(e instanceof Error ? e.message : '프로필 생성 실패')
    } finally {
      setProfileBusy(false)
    }
  }

  const handleActivateProfile = async (profileId: string) => {
    setProfileBusy(true)
    setError(null)
    try {
      const updated = await api.activateProfile(profileId)
      setForm(updated)
      setModels([])
      await onProfilesChanged()
      onSaved(updated)
    } catch (e) {
      setError(e instanceof Error ? e.message : '프로필 전환 실패')
    } finally {
      setProfileBusy(false)
    }
  }

  const handleDeleteProfile = async (profileId: string) => {
    setProfileBusy(true)
    setError(null)
    try {
      await api.deleteProfile(profileId)
      if (form.active_profile_id === profileId) {
        setForm((prev) => ({ ...prev, active_profile_id: null }))
      }
      await onProfilesChanged()
    } catch (e) {
      setError(e instanceof Error ? e.message : '프로필 삭제 실패')
    } finally {
      setProfileBusy(false)
    }
  }

  const applyPreset = (preset: 'ollama' | 'openai' | 'openrouter') => {
    if (preset === 'ollama') {
      setForm((prev) => ({
        ...prev,
        active_profile_id: null,
        base_url: 'http://127.0.0.1:11434/v1',
        api_key: 'ollama',
        model: 'qwen3:8b',
      }))
      setNewProfileName('Ollama (로컬)')
    } else if (preset === 'openai') {
      setForm((prev) => ({
        ...prev,
        active_profile_id: null,
        base_url: 'https://api.openai.com/v1',
        api_key: '',
        model: 'gpt-4o-mini',
      }))
      setNewProfileName('OpenAI')
    } else {
      setForm((prev) => ({
        ...prev,
        active_profile_id: null,
        base_url: 'https://openrouter.ai/api/v1',
        api_key: '',
        model: 'openai/gpt-4o-mini',
      }))
      setNewProfileName('OpenRouter')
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
          {/* Saved provider profiles */}
          <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3 space-y-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-xs font-medium text-zinc-300">
                <Database className="w-3.5 h-3.5 text-violet-400" />
                시맨틱 검색 인덱스 (RAG)
                {ragStatus && ragStatus.chunk_count > 0 && (
                  <span className="text-[11px] text-zinc-500 font-normal">
                    ({ragStatus.file_count}개 파일 / {ragStatus.chunk_count}청크)
                  </span>
                )}
              </div>
              <button
                type="button"
                disabled={ragBusy}
                onClick={async () => {
                  setRagBusy(true)
                  setError(null)
                  try {
                    await api.updateSettings({
                      workspace_dir: form.workspace_dir,
                      embedding_model: form.embedding_model,
                    })
                    const updated = await api.indexRagWorkspace()
                    setRagStatus(updated)
                  } catch (e) {
                    setError(e instanceof Error ? e.message : '인덱싱 실패')
                  } finally {
                    setRagBusy(false)
                  }
                }}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-zinc-800 hover:bg-zinc-700 disabled:opacity-40 text-[11px] text-zinc-200 cursor-pointer"
              >
                {ragBusy ? <Loader2 className="w-3 h-3 animate-spin" /> : <RefreshCw className="w-3 h-3" />}
                워크스페이스 인덱싱
              </button>
            </div>
            <div className="flex items-center gap-2">
              <label className="text-[11px] text-zinc-400 shrink-0">임베딩 모델</label>
              <input
                value={form.embedding_model}
                onChange={(e) => setForm({ ...form, embedding_model: e.target.value })}
                placeholder="nomic-embed-text"
                className="flex-1 px-2.5 py-1 rounded bg-zinc-950 border border-zinc-800 text-xs font-mono text-zinc-100 focus:outline-none focus:border-violet-500"
              />
            </div>
          </div>

          <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-zinc-300">
                저장된 프로바이더 프로필 ({profiles.length})
              </span>
              <div className="flex items-center gap-1.5">
                {(['ollama', 'openai', 'openrouter'] as const).map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => applyPreset(p)}
                    className="px-2 py-0.5 rounded bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-[11px] text-zinc-400 hover:text-zinc-200 cursor-pointer"
                  >
                    + {p === 'ollama' ? 'Ollama' : p === 'openai' ? 'OpenAI' : 'OpenRouter'}
                  </button>
                ))}
              </div>
            </div>

            {profiles.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {profiles.map((p) => {
                  const active = form.active_profile_id === p.id
                  return (
                    <div
                      key={p.id}
                      className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs ${
                        active
                          ? 'border-violet-500/60 bg-violet-950/40 text-violet-200'
                          : 'border-zinc-800 bg-zinc-900 text-zinc-300'
                      }`}
                    >
                      <button
                        type="button"
                        disabled={profileBusy}
                        onClick={() => handleActivateProfile(p.id)}
                        className="inline-flex items-center gap-1.5 cursor-pointer"
                      >
                        {active && <Check className="w-3 h-3 text-violet-400" />}
                        <span>{p.name}</span>
                        <span className="text-[11px] text-zinc-500 font-mono">({p.default_model})</span>
                      </button>
                      {profiles.length > 1 && (
                        <button
                          type="button"
                          disabled={profileBusy}
                          onClick={() => handleDeleteProfile(p.id)}
                          title="프로필 삭제"
                          className="ml-0.5 p-0.5 rounded hover:bg-rose-900/50 text-zinc-500 hover:text-rose-300 cursor-pointer"
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      )}
                    </div>
                  )
                })}
              </div>
            )}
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

          {/* Ollama runtime status panel */}
          {ollamaStatus?.available && (
            <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3 space-y-2">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 text-xs font-medium text-zinc-300">
                  <Cpu className="w-3.5 h-3.5 text-emerald-400" />
                  Ollama 런타임 ({ollamaStatus.models.length}개 로드됨)
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={ollamaBusy || !form.model.trim()}
                    onClick={async () => {
                      setOllamaBusy(true)
                      try {
                        await api.preloadOllamaModel(form.model.trim(), -1)
                        await refreshOllama()
                      } catch (e) {
                        setError(e instanceof Error ? e.message : '모델 로드 실패')
                      } finally {
                        setOllamaBusy(false)
                      }
                    }}
                    className="px-2 py-0.5 rounded bg-zinc-800 hover:bg-zinc-700 disabled:opacity-40 text-[11px] text-zinc-200 cursor-pointer"
                    title="현재 선택 모델을 메모리에 상주(-1) 로드"
                  >
                    상주 로드
                  </button>
                  <button
                    type="button"
                    disabled={ollamaBusy}
                    onClick={refreshOllama}
                    className="p-1 rounded hover:bg-zinc-800 text-zinc-400 hover:text-zinc-200 cursor-pointer"
                    title="Ollama 상태 새로고침"
                  >
                    <RefreshCw className={`w-3 h-3 ${ollamaBusy ? 'animate-spin' : ''}`} />
                  </button>
                </div>
              </div>
              {ollamaStatus.models.length === 0 ? (
                <div className="text-[11px] text-zinc-500">
                  현재 메모리에 로드된 모델이 없습니다.
                </div>
              ) : (
                <div className="space-y-1.5">
                  {ollamaStatus.models.map((m) => {
                    const gb = ((m.size_vram || m.size) / 1e9).toFixed(1)
                    return (
                      <div
                        key={m.name}
                        className="flex items-center justify-between gap-2 rounded bg-zinc-900 border border-zinc-800 px-2.5 py-1.5 text-xs"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="font-mono text-zinc-200 truncate">{m.name}</span>
                          <span className="text-[11px] text-zinc-500">{gb} GB</span>
                        </div>
                        <button
                          type="button"
                          disabled={ollamaBusy}
                          onClick={async () => {
                            setOllamaBusy(true)
                            try {
                              await api.unloadOllamaModel(m.name)
                              await refreshOllama()
                            } catch (e) {
                              setError(e instanceof Error ? e.message : '언로드 실패')
                            } finally {
                              setOllamaBusy(false)
                            }
                          }}
                          className="px-2 py-0.5 rounded bg-rose-950/60 hover:bg-rose-900/70 border border-rose-500/30 text-[11px] text-rose-300 cursor-pointer shrink-0"
                        >
                          언로드
                        </button>
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          )}

          {/* Save current endpoint as new profile */}
          <div className="flex gap-2 items-center">
            <input
              value={newProfileName}
              onChange={(e) => setNewProfileName(e.target.value)}
              placeholder="새 프로필 이름 (현재 URL/Key/모델 저장)"
              className="flex-1 px-3 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs placeholder-zinc-500 focus:outline-none focus:border-violet-500"
            />
            <button
              type="button"
              disabled={profileBusy || !newProfileName.trim()}
              onClick={handleSaveAsProfile}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 disabled:opacity-40 text-xs text-zinc-200 cursor-pointer shrink-0"
            >
              <Plus className="w-3.5 h-3.5" />
              프로필로 저장
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="md:col-span-2 space-y-1.5">
              <label className="block text-xs text-zinc-400">작업 디렉토리 (workspace_dir)</label>
              <input
                value={form.workspace_dir}
                onChange={(e) => setForm({ ...form, workspace_dir: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-zinc-100 text-xs font-mono focus:outline-none focus:border-violet-500"
              />
              <label className="inline-flex items-center gap-2 text-xs text-zinc-400 cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={form.restrict_to_workspace}
                  onChange={(e) => setForm({ ...form, restrict_to_workspace: e.target.checked })}
                  className="rounded border-zinc-700 bg-zinc-900 accent-violet-500"
                />
                작업 디렉터리 내부로만 파일·셸 경로 접근 제한 (권장)
              </label>
              <label className="flex items-center gap-2 text-xs text-zinc-400 cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={form.load_workspace_instructions}
                  onChange={(e) =>
                    setForm({ ...form, load_workspace_instructions: e.target.checked })
                  }
                  className="rounded border-zinc-700 bg-zinc-900 accent-violet-500"
                />
                <span>
                  워크스페이스 규칙 파일(<code>.hearth.md</code> / <code>AGENTS.md</code>) 자동 로드
                </span>
                {loadedInstFile && form.load_workspace_instructions && (
                  <span className="px-1.5 py-0.5 rounded bg-emerald-950/50 border border-emerald-500/30 text-[10px] font-mono text-emerald-300">
                    {loadedInstFile} 감지됨
                  </span>
                )}
              </label>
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

          <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3 space-y-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-xs font-medium text-zinc-300">
                <Database className="w-3.5 h-3.5 text-violet-400" />
                시맨틱 검색 인덱스 (RAG)
                {ragStatus && ragStatus.chunk_count > 0 && (
                  <span className="text-[11px] text-zinc-500 font-normal">
                    ({ragStatus.file_count}개 파일 / {ragStatus.chunk_count}청크)
                  </span>
                )}
              </div>
              <button
                type="button"
                disabled={ragBusy}
                onClick={async () => {
                  setRagBusy(true)
                  setError(null)
                  try {
                    await api.updateSettings({
                      workspace_dir: form.workspace_dir,
                      embedding_model: form.embedding_model,
                    })
                    const updated = await api.indexRagWorkspace()
                    setRagStatus(updated)
                  } catch (e) {
                    setError(e instanceof Error ? e.message : '인덱싱 실패')
                  } finally {
                    setRagBusy(false)
                  }
                }}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-zinc-800 hover:bg-zinc-700 disabled:opacity-40 text-[11px] text-zinc-200 cursor-pointer"
              >
                {ragBusy ? <Loader2 className="w-3 h-3 animate-spin" /> : <RefreshCw className="w-3 h-3" />}
                워크스페이스 인덱싱
              </button>
            </div>
            <div className="flex items-center gap-2">
              <label className="text-[11px] text-zinc-400 shrink-0">임베딩 모델</label>
              <input
                value={form.embedding_model}
                onChange={(e) => setForm({ ...form, embedding_model: e.target.value })}
                placeholder="nomic-embed-text"
                className="flex-1 px-2.5 py-1 rounded bg-zinc-950 border border-zinc-800 text-xs font-mono text-zinc-100 focus:outline-none focus:border-violet-500"
              />
            </div>
          </div>

          <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3 space-y-2.5">
            <div className="text-xs font-medium text-zinc-300">
              슬래시 프롬프트 프리셋 ({presets.length}) — 채팅창에서 `/` 입력으로 호출
            </div>
            {presets.length > 0 && (
              <div className="space-y-1.5">
                {presets.map((p) => (
                  <div
                    key={p.id}
                    className="flex items-start justify-between gap-2 rounded bg-zinc-900 border border-zinc-800 px-2.5 py-1.5 text-xs"
                  >
                    <div className="min-w-0">
                      <span className="font-mono text-violet-300">/{p.command}</span>
                      <span className="ml-2 text-zinc-200 font-medium">{p.title}</span>
                      <div className="text-[11px] text-zinc-500 truncate max-w-md">{p.content}</div>
                    </div>
                    <button
                      type="button"
                      onClick={async () => {
                        await api.deletePreset(p.id)
                        await onProfilesChanged()
                      }}
                      className="p-1 rounded hover:bg-rose-900/50 text-zinc-500 hover:text-rose-300 cursor-pointer shrink-0"
                      title="프리셋 삭제"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2 pt-1">
              <input
                value={presetCmd}
                onChange={(e) => setPresetCmd(e.target.value.replace(/[^a-zA-Z0-9_-]/g, ''))}
                placeholder="명령어 (예: commit)"
                className="px-2.5 py-1.5 rounded bg-zinc-950 border border-zinc-800 text-xs font-mono text-zinc-100 focus:outline-none"
              />
              <input
                value={presetTitle}
                onChange={(e) => setPresetTitle(e.target.value)}
                placeholder="표시 이름"
                className="px-2.5 py-1.5 rounded bg-zinc-950 border border-zinc-800 text-xs text-zinc-100 focus:outline-none"
              />
              <button
                type="button"
                disabled={!presetCmd.trim() || !presetTitle.trim() || !presetContent.trim()}
                onClick={async () => {
                  try {
                    await api.createPreset({
                      command: presetCmd.trim(),
                      title: presetTitle.trim(),
                      content: presetContent,
                    })
                    setPresetCmd('')
                    setPresetTitle('')
                    setPresetContent('')
                    await onProfilesChanged()
                  } catch (e) {
                    setError(e instanceof Error ? e.message : '프리셋 추가 실패')
                  }
                }}
                className="inline-flex items-center justify-center gap-1 px-2.5 py-1.5 rounded bg-zinc-800 hover:bg-zinc-700 disabled:opacity-40 text-xs text-zinc-200 cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" /> 프리셋 추가
              </button>
            </div>
            <textarea
              rows={2}
              value={presetContent}
              onChange={(e) => setPresetContent(e.target.value)}
              placeholder="슬래시 명령어 선택 시 삽입할 프롬프트 내용"
              className="w-full px-2.5 py-1.5 rounded bg-zinc-950 border border-zinc-800 text-xs text-zinc-100 focus:outline-none"
            />
          </div>

          <div className="rounded-lg border border-zinc-800 bg-zinc-900/50 p-3 space-y-2">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-xs font-medium text-zinc-300">
                <Wrench className="w-3.5 h-3.5 text-sky-400" />
                도구 활성화 ({tools.length - form.disabled_tools.filter((n) => tools.some((t) => t.name === n)).length} / {tools.length})
              </div>
              <div className="flex items-center gap-2 text-[11px]">
                <button
                  type="button"
                  onClick={() => setForm({ ...form, disabled_tools: [] })}
                  className="text-zinc-400 hover:text-zinc-200 cursor-pointer"
                >
                  모두 켜기
                </button>
                <button
                  type="button"
                  onClick={() => setForm({ ...form, disabled_tools: tools.map((t) => t.name) })}
                  className="text-zinc-400 hover:text-zinc-200 cursor-pointer"
                >
                  모두 끄기
                </button>
              </div>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {tools.map((t) => {
                const isDisabled = form.disabled_tools.includes(t.name)
                return (
                  <button
                    key={t.name}
                    type="button"
                    title={`${t.description} (${isDisabled ? '비활성 — 클릭해 켜기' : '활성 — 클릭해 끄기'})`}
                    onClick={() => {
                      const next = isDisabled
                        ? form.disabled_tools.filter((n) => n !== t.name)
                        : [...form.disabled_tools, t.name]
                      setForm({ ...form, disabled_tools: next })
                    }}
                    className={`px-2 py-0.5 rounded text-[11px] font-mono border transition-colors cursor-pointer ${
                      isDisabled
                        ? 'border-zinc-800 bg-zinc-950 text-zinc-600 line-through'
                        : t.risk_level === 'risky'
                          ? 'border-amber-500/40 bg-amber-950/30 text-amber-300'
                          : 'border-zinc-700 bg-zinc-800 text-zinc-300'
                    }`}
                  >
                    {t.name}
                  </button>
                )
              })}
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
