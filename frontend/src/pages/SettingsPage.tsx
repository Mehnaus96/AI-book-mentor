import React, { useEffect, useState } from 'react'
import { CheckCircle2, Loader2, PlugZap, Save, ShieldCheck } from 'lucide-react'
import { apiRequest } from '../lib/api'

export function SettingsPage() {
  const [prefs, setPrefs] = useState<any>(null)
  const [apiKeyInput, setApiKeyInput] = useState('')
  const [interestsInput, setInterestsInput] = useState('')
  const [categoriesInput, setCategoriesInput] = useState('')
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [statusMsg, setStatusMsg] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null)

  useEffect(() => {
    apiRequest('/preferences')
      .then((p) => {
        setPrefs(p)
        setInterestsInput((p.interests || []).join(', '))
        setCategoriesInput((p.preferred_categories || []).join(', '))
      })
      .catch((e) => setStatusMsg({ kind: 'err', text: e.message }))
  }, [])

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true); setStatusMsg(null)
    try {
      const updated = await apiRequest('/preferences', {
        method: 'PUT',
        body: JSON.stringify({
          llm_provider: prefs.llm_provider,
          llm_base_url: prefs.llm_base_url,
          llm_model: prefs.llm_model,
          llm_api_key: apiKeyInput.trim() || undefined,
          allow_external_llm: prefs.allow_external_llm,
          embedding_provider: prefs.embedding_provider,
          embedding_model: prefs.embedding_model,
          reading_goal_minutes: Number(prefs.reading_goal_minutes) || 30,
          interests: interestsInput.split(',').map((x) => x.trim()).filter(Boolean),
          preferred_categories: categoriesInput.split(',').map((x) => x.trim()).filter(Boolean),
        }),
      })
      setPrefs(updated)
      setApiKeyInput('')
      setStatusMsg({ kind: 'ok', text: 'Settings saved securely. API keys are encrypted server-side and never exposed to the browser.' })
    } catch (e: any) {
      setStatusMsg({ kind: 'err', text: e.message })
    } finally {
      setSaving(false)
    }
  }

  const testConnection = async () => {
    setTesting(true); setStatusMsg(null)
    try {
      const res = await apiRequest('/preferences/test-llm', { method: 'POST' })
      setStatusMsg({ kind: 'ok', text: `${res.provider} (${res.model}): ${res.message}` })
    } catch (e: any) {
      setStatusMsg({ kind: 'err', text: e.message })
    } finally {
      setTesting(false)
    }
  }

  if (!prefs) {
    return (
      <div className="py-20 flex justify-center">
        <Loader2 className="h-6 w-6 animate-spin text-[#B46B1B]" />
      </div>
    )
  }

  return (
    <form onSubmit={save} className="space-y-6 max-w-3xl">
      <div>
        <p className="text-xs uppercase tracking-[0.16em] text-[#B46B1B] font-semibold mb-1">Configuration</p>
        <h1 className="font-editorial text-3xl font-medium text-[#172033]">Settings & AI Providers</h1>
        <p className="text-sm text-[#5A6478] mt-1">Configure your LLM provider, local embeddings, privacy consent, and reading interests.</p>
      </div>

      {statusMsg && (
        <div className={`rounded-xl border px-4 py-3 text-sm flex items-center gap-2 ${
          statusMsg.kind === 'ok' ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-red-50 border-red-200 text-red-700'
        }`}>
          {statusMsg.kind === 'ok' && <CheckCircle2 className="h-4 w-4 shrink-0" />}
          <span>{statusMsg.text}</span>
        </div>
      )}

      {/* Modular AI Provider */}
      <div className="bm-card p-6 space-y-4">
        <h2 className="font-editorial text-xl text-[#172033]">LLM Provider</h2>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          {[
            { key: 'extractive', title: 'Local Extractive', desc: 'Offline grounded excerpts. Zero external calls.' },
            { key: 'ollama', title: 'Local Ollama', desc: 'Private local LLM via http://localhost:11434.' },
            { key: 'openai', title: 'OpenAI-Compatible', desc: 'OpenAI, Groq, OpenRouter, LM Studio, vLLM.' },
          ].map((opt) => (
            <button
              key={opt.key}
              type="button"
              onClick={() => setPrefs({ ...prefs, llm_provider: opt.key })}
              className={`p-3.5 rounded-xl border text-left transition ${
                prefs.llm_provider === opt.key ? 'bg-[#FDF3E4] border-[#B46B1B]' : 'bg-[#FAF8F4] border-[#E6DFD3]'
              }`}
            >
              <div className="text-sm font-semibold text-[#172033]">{opt.title}</div>
              <div className="text-[11.5px] text-[#5A6478] mt-0.5">{opt.desc}</div>
            </button>
          ))}
        </div>

        {prefs.llm_provider !== 'extractive' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
            <div>
              <label className="text-xs font-medium text-[#3D475B] mb-1 block">Base URL</label>
              <input
                className="bm-input font-mono text-xs"
                value={prefs.llm_base_url}
                onChange={(e) => setPrefs({ ...prefs, llm_base_url: e.target.value })}
                placeholder={prefs.llm_provider === 'ollama' ? 'http://localhost:11434' : 'https://api.openai.com/v1'}
              />
            </div>
            <div>
              <label className="text-xs font-medium text-[#3D475B] mb-1 block">Model Name</label>
              <input
                className="bm-input font-mono text-xs"
                value={prefs.llm_model}
                onChange={(e) => setPrefs({ ...prefs, llm_model: e.target.value })}
                placeholder={prefs.llm_provider === 'ollama' ? 'llama3.2' : 'gpt-4o-mini'}
              />
            </div>
            {prefs.llm_provider === 'openai' && (
              <div className="sm:col-span-2">
                <label className="text-xs font-medium text-[#3D475B] mb-1 block">
                  API Key {prefs.has_api_key && <span className="text-emerald-700 font-mono ml-1">(saved encrypted)</span>}
                </label>
                <input
                  type="password"
                  className="bm-input font-mono text-xs"
                  value={apiKeyInput}
                  onChange={(e) => setApiKeyInput(e.target.value)}
                  placeholder={prefs.has_api_key ? 'Leave blank to keep existing key' : 'sk-...'}
                />
              </div>
            )}
          </div>
        )}

        {/* Privacy Consent Gate */}
        <div className="rounded-xl bg-[#FAF8F4] border border-[#E6DFD3] p-4 flex items-start gap-3">
          <ShieldCheck className="h-5 w-5 text-[#B46B1B] shrink-0 mt-0.5" />
          <label className="text-xs text-[#2F394D] leading-relaxed flex-1 cursor-pointer">
            <input
              type="checkbox"
              checked={prefs.allow_external_llm}
              onChange={(e) => setPrefs({ ...prefs, allow_external_llm: e.target.checked })}
              className="mr-2 accent-[#B46B1B]"
            />
            <strong>Allow sending retrieved book excerpts to external AI providers.</strong> When unchecked, BookMentor AI blocks any outbound book content transmission to remote LLM endpoints.
          </label>
        </div>

        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={testConnection} disabled={testing} className="bm-btn-secondary px-4 py-2 text-xs flex items-center gap-1.5">
            {testing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <PlugZap className="h-3.5 w-3.5 text-[#B46B1B]" />}
            Test Connection
          </button>
        </div>
      </div>

      {/* Embeddings & Reading Preferences */}
      <div className="bm-card p-6 space-y-4">
        <h2 className="font-editorial text-xl text-[#172033]">Embeddings & Reading Profile</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="text-xs font-medium text-[#3D475B] mb-1 block">Embedding Engine</label>
            <select
              className="bm-input"
              value={prefs.embedding_provider}
              onChange={(e) => setPrefs({ ...prefs, embedding_provider: e.target.value })}
            >
              <option value="local_hash">Local 384-d Feature-Hashed TF-IDF (Offline)</option>
              <option value="ollama">Ollama (nomic-embed-text)</option>
              <option value="openai">OpenAI (text-embedding-3-small)</option>
            </select>
          </div>
          <div>
            <label className="text-xs font-medium text-[#3D475B] mb-1 block">Daily Reading Goal (minutes)</label>
            <input
              type="number"
              min={5}
              max={480}
              className="bm-input"
              value={prefs.reading_goal_minutes}
              onChange={(e) => setPrefs({ ...prefs, reading_goal_minutes: e.target.value })}
            />
          </div>
          <div className="sm:col-span-2">
            <label className="text-xs font-medium text-[#3D475B] mb-1 block">Interests (comma-separated)</label>
            <input className="bm-input" value={interestsInput} onChange={(e) => setInterestsInput(e.target.value)} placeholder="habit formation, focus, AI security, RAG" />
          </div>
          <div className="sm:col-span-2">
            <label className="text-xs font-medium text-[#3D475B] mb-1 block">Preferred Categories (comma-separated)</label>
            <input className="bm-input" value={categoriesInput} onChange={(e) => setCategoriesInput(e.target.value)} placeholder="Psychology & Habits, Productivity, Cybersecurity" />
          </div>
        </div>
      </div>

      <button type="submit" disabled={saving} className="bm-btn-primary px-6 py-2.5 text-sm flex items-center gap-2">
        {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
        Save Preferences
      </button>
    </form>
  )
}
