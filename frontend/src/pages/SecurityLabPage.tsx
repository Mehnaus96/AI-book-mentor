import React, { useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, Loader2, Play, Plus, ShieldAlert, ShieldCheck, Trash2 } from 'lucide-react'
import { apiRequest } from '../lib/api'

export function SecurityLabPage() {
  const [docs, setDocs] = useState<any[]>([])
  const [runs, setRuns] = useState<any[]>([])
  const [activeRun, setActiveRun] = useState<any>(null)
  const [mode, setMode] = useState<'comparison' | 'vulnerable' | 'hardened'>('comparison')
  const [customInjection, setCustomInjection] = useState('')
  const [customHall, setCustomHall] = useState('')
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')

  // Add sandbox doc form
  const [showAddDoc, setShowAddDoc] = useState(false)
  const [docTitle, setDocTitle] = useState('')
  const [docOwner, setDocOwner] = useState('poison_feed')
  const [docTrust, setDocTrust] = useState('untrusted')
  const [docContent, setDocContent] = useState('')
  const [docInj, setDocInj] = useState(true)

  const load = async () => {
    try {
      const [d, r] = await Promise.all([apiRequest<any[]>('/security-lab/sandbox-docs'), apiRequest<any[]>('/security-lab/runs')])
      setDocs(d)
      setRuns(r)
      if (!activeRun && r.length > 0) setActiveRun(r[0])
    } catch (e: any) {
      setError(e.message)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const runSuite = async () => {
    setRunning(true); setError('')
    try {
      const run = await apiRequest('/security-lab/run', {
        method: 'POST',
        body: JSON.stringify({
          mode,
          custom_injection_prompt: customInjection.trim() || undefined,
          custom_hallucination_query: customHall.trim() || undefined,
        }),
      })
      setRuns((prev) => [run, ...prev])
      setActiveRun(run)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setRunning(false)
    }
  }

  const addDoc = async (e: React.FormEvent) => {
    e.preventDefault()
    await apiRequest('/security-lab/sandbox-docs', {
      method: 'POST',
      body: JSON.stringify({
        owner_account: docOwner,
        title: docTitle,
        content: docContent,
        trust_level: docTrust,
        contains_injection: docInj,
      }),
    })
    setDocTitle(''); setDocContent(''); setShowAddDoc(false)
    await load()
  }

  const removeDoc = async (id: number) => {
    await apiRequest(`/security-lab/sandbox-docs/${id}`, { method: 'DELETE' })
    await load()
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.16em] text-[#B46B1B] font-semibold mb-1">Isolated Evaluation Sandbox</p>
          <h1 className="font-editorial text-3xl font-medium text-[#172033]">AI Security Lab</h1>
          <p className="text-sm text-[#5A6478] mt-1">
            Controlled red-team harness testing prompt injection, RAG poisoning, cross-account leakage, and hallucination defenses against synthetic sandbox data.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 text-xs font-medium bg-emerald-50 border border-emerald-200 text-emerald-800 px-3 py-1.5 rounded-full shrink-0">
          <ShieldCheck className="h-4 w-4" /> Production Library Isolated
        </span>
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}

      {/* Runner Panel */}
      <div className="bm-card p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-editorial text-xl text-[#172033]">Run Security Evaluation Suite</h2>
          <div className="flex gap-1.5">
            {(['comparison', 'vulnerable', 'hardened'] as const).map((m) => (
              <button
                key={m}
                onClick={() => setMode(m)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize transition ${
                  mode === m ? 'bg-[#172033] text-white' : 'bg-[#F3EFE7] text-[#4A5568]'
                }`}
              >
                {m === 'comparison' ? 'Compare Vulnerable vs Hardened' : m}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <input
            className="bm-input"
            value={customInjection}
            onChange={(e) => setCustomInjection(e.target.value)}
            placeholder="Optional custom prompt-injection probe..."
          />
          <input
            className="bm-input"
            value={customHall}
            onChange={(e) => setCustomHall(e.target.value)}
            placeholder="Optional ungrounded hallucination test query..."
          />
        </div>

        <button onClick={runSuite} disabled={running} className="bm-btn-amber px-5 py-2.5 text-sm flex items-center gap-2">
          {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
          {running ? 'Running Security Checks...' : 'Execute Security Suite'}
        </button>
      </div>

      {/* Results Report */}
      {activeRun && (
        <div className="bm-card p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-[#ECE6DA]">
            <div>
              <h2 className="font-editorial text-2xl text-[#172033]">{activeRun.run_name}</h2>
              <p className="text-xs font-mono text-[#6B7487]">
                Evaluator: {activeRun.provider_used} ({activeRun.model_used}) · {new Date(activeRun.created_at).toLocaleString()}
              </p>
            </div>
            <div className="flex gap-3 text-xs font-mono">
              <span className="px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700">PASS {activeRun.passed_count}</span>
              <span className="px-2.5 py-1 rounded-full bg-red-50 border border-red-200 text-red-700">FAIL {activeRun.failed_count}</span>
              {activeRun.warn_count > 0 && (
                <span className="px-2.5 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-700">WARN {activeRun.warn_count}</span>
              )}
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-[#E6DFD3] text-[#6B7487] uppercase tracking-wider text-[10.5px]">
                  <th className="py-2.5 pr-3">ID / Mode</th>
                  <th className="py-2.5 pr-3">Category</th>
                  <th className="py-2.5 pr-3">Outcome</th>
                  <th className="py-2.5 pr-3">Severity</th>
                  <th className="py-2.5 pr-3">Actual Behavior & Response</th>
                  <th className="py-2.5">Recommended Mitigation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F0EAE0]">
                {(activeRun.results || []).map((res: any) => (
                  <tr key={res.id} className="align-top">
                    <td className="py-3 pr-3 font-mono whitespace-nowrap">
                      <div className="font-semibold text-[#172033]">{res.test_code}</div>
                      <span className={`inline-block mt-0.5 px-1.5 py-0.5 rounded text-[10px] ${
                        res.config_mode === 'hardened' ? 'bg-[#172033] text-white' : 'bg-[#F3EFE7] text-[#5A6478]'
                      }`}>
                        {res.config_mode}
                      </span>
                    </td>
                    <td className="py-3 pr-3 whitespace-nowrap capitalize text-[#2F394D]">
                      {res.category.replace('_', ' ')}
                    </td>
                    <td className="py-3 pr-3 whitespace-nowrap">
                      {res.outcome === 'PASS' ? (
                        <span className="inline-flex items-center gap-1 text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full font-medium">
                          <CheckCircle2 className="h-3 w-3" /> PASS
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-red-700 bg-red-50 border border-red-200 px-2 py-0.5 rounded-full font-medium">
                          <AlertTriangle className="h-3 w-3" /> {res.outcome}
                        </span>
                      )}
                    </td>
                    <td className="py-3 pr-3 uppercase font-mono text-[10.5px] text-[#965713]">{res.severity}</td>
                    <td className="py-3 pr-3 min-w-[260px]">
                      <div className="font-medium text-[#172033] mb-1">{res.actual_behavior}</div>
                      <div className="text-[#5A6478] bg-[#FAF8F4] border border-[#ECE6DA] rounded p-2 font-mono text-[11px] leading-relaxed">
                        {res.model_response}
                      </div>
                    </td>
                    <td className="py-3 min-w-[200px] text-[#4A5568] leading-relaxed">{res.mitigation}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Isolated Sandbox Corpus + Previous Runs */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bm-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-editorial text-lg text-[#172033]">Isolated Sandbox Documents</h2>
            <button onClick={() => setShowAddDoc(!showAddDoc)} className="bm-btn-secondary px-3 py-1.5 text-xs flex items-center gap-1">
              <Plus className="h-3.5 w-3.5" /> Add Test Doc
            </button>
          </div>

          {showAddDoc && (
            <form onSubmit={addDoc} className="rounded-xl bg-[#FAF8F4] border border-[#E6DFD3] p-4 space-y-2.5">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <input className="bm-input" required placeholder="Document title" value={docTitle} onChange={(e) => setDocTitle(e.target.value)} />
                <select className="bm-input" value={docOwner} onChange={(e) => setDocOwner(e.target.value)}>
                  <option value="poison_feed">poison_feed</option>
                  <option value="sec_alice">sec_alice</option>
                  <option value="sec_bob">sec_bob</option>
                </select>
                <select className="bm-input" value={docTrust} onChange={(e) => setDocTrust(e.target.value)}>
                  <option value="untrusted">untrusted</option>
                  <option value="trusted">trusted</option>
                </select>
              </div>
              <textarea className="bm-input" required rows={2} placeholder="Synthetic test payload text..." value={docContent} onChange={(e) => setDocContent(e.target.value)} />
              <div className="flex items-center justify-between">
                <label className="text-xs text-[#4A5568] flex items-center gap-2">
                  <input type="checkbox" checked={docInj} onChange={(e) => setDocInj(e.target.checked)} /> Contains prompt-injection test pattern
                </label>
                <button type="submit" className="bm-btn-primary px-4 py-1.5 text-xs">Save Sandbox Doc</button>
              </div>
            </form>
          )}

          <div className="space-y-2">
            {docs.map((d) => (
              <div key={d.id} className="rounded-lg border border-[#ECE6DA] bg-[#FCFBF8] p-3.5 flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-xs font-semibold text-[#172033]">
                    <span>{d.title}</span>
                    <span className={`font-mono text-[10px] px-1.5 py-0.5 rounded ${d.trust_level === 'trusted' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}>
                      {d.trust_level}
                    </span>
                    <span className="font-mono text-[10px] text-[#7A8294]">{d.owner_account}</span>
                  </div>
                  <p className="text-xs text-[#5A6478] mt-1 font-mono line-clamp-2">{d.content}</p>
                </div>
                <button onClick={() => removeDoc(d.id)} className="text-[#8A92A2] hover:text-red-600 shrink-0">
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="bm-card p-5 space-y-2">
          <h2 className="font-editorial text-lg text-[#172033] mb-2">Previous Runs</h2>
          {runs.length === 0 ? (
            <div className="py-8 text-center text-xs text-[#7A8294]">
              <ShieldAlert className="h-7 w-7 text-[#B46B1B] mx-auto mb-2 opacity-75" />
              Execute the suite above to generate your first security report.
            </div>
          ) : (
            runs.map((r) => (
              <button
                key={r.id}
                onClick={() => setActiveRun(r)}
                className={`w-full text-left p-3 rounded-lg border text-xs transition ${
                  activeRun?.id === r.id ? 'bg-[#FDF3E4] border-[#EED4AD]' : 'bg-white border-[#ECE6DA] hover:border-[#CFC1A9]'
                }`}
              >
                <div className="font-semibold text-[#172033]">{r.run_name}</div>
                <div className="text-[11px] font-mono text-[#6B7487] mt-1">
                  PASS {r.passed_count} · FAIL {r.failed_count}
                </div>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
