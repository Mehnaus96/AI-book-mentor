import { useEffect, useState } from 'react'
import { Download, FileText, Loader2, Sparkles, Trash2 } from 'lucide-react'
import { apiRequest, downloadAuthenticatedFile } from '../lib/api'
import { MarkdownView } from '../components/MarkdownView'

const SUMMARY_TYPES = [
  { key: 'short', label: 'Short Summary' },
  { key: 'detailed', label: 'Detailed Summary' },
  { key: 'chapter', label: 'Chapter Summary' },
  { key: 'takeaways', label: 'Key Takeaways' },
  { key: 'arguments', label: 'Important Arguments' },
  { key: 'lessons', label: 'Practical Lessons' },
  { key: 'quotations', label: 'Verified Quotations' },
  { key: 'flashcards', label: 'Flashcards' },
]

export function SummariesPage() {
  const [books, setBooks] = useState<any[]>([])
  const [bookDetail, setBookDetail] = useState<any>(null)
  const [bookId, setBookId] = useState<number>(0)
  const [chapterId, setChapterId] = useState<string>('')
  const [summaryType, setSummaryType] = useState('takeaways')
  const [summaries, setSummaries] = useState<any[]>([])
  const [selected, setSelected] = useState<any>(null)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState('')
  const [flipped, setFlipped] = useState<Record<number, boolean>>({})

  useEffect(() => {
    Promise.all([apiRequest<any[]>('/books'), apiRequest<any[]>('/summaries')])
      .then(([b, s]) => {
        const ready = b.filter((x) => x.processing_status === 'completed')
        setBooks(ready)
        if (ready.length > 0) setBookId(ready[0].id)
        setSummaries(s)
        if (s.length > 0) setSelected(s[0])
      })
      .catch((e) => setError(e.message))
  }, [])

  useEffect(() => {
    if (!bookId) return
    apiRequest(`/books/${bookId}`).then(setBookDetail).catch(() => {})
    setChapterId('')
  }, [bookId])

  const generate = async () => {
    if (!bookId) return
    setGenerating(true); setError('')
    try {
      const rec = await apiRequest('/summaries/generate', {
        method: 'POST',
        body: JSON.stringify({
          book_id: bookId,
          summary_type: summaryType,
          chapter_id: chapterId ? Number(chapterId) : null,
        }),
      })
      setSummaries((prev) => [rec, ...prev])
      setSelected(rec)
      setFlipped({})
    } catch (e: any) {
      setError(e.message)
    } finally {
      setGenerating(false)
    }
  }

  const remove = async (id: number) => {
    await apiRequest(`/summaries/${id}`, { method: 'DELETE' })
    const next = summaries.filter((x) => x.id !== id)
    setSummaries(next)
    setSelected(next[0] || null)
  }

  const cards = selected?.structured_data?.flashcards || []

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs uppercase tracking-[0.16em] text-[#B46B1B] font-semibold mb-1">Distillation Workspace</p>
        <h1 className="font-editorial text-3xl font-medium text-[#172033]">Summarization Engine</h1>
        <p className="text-sm text-[#5A6478] mt-1">Generate structured summaries, strictly verbatim quotations, and flashcards — exportable to Markdown or PDF.</p>
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}

      <div className="bm-card p-5 grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
        <div className="md:col-span-4">
          <label className="text-xs font-medium text-[#3D475B] mb-1 block">Book</label>
          <select className="bm-input" value={bookId} onChange={(e) => setBookId(Number(e.target.value))}>
            {books.length === 0 && <option value={0}>Upload a book first</option>}
            {books.map((b) => <option key={b.id} value={b.id}>{b.title}</option>)}
          </select>
        </div>
        <div className="md:col-span-3">
          <label className="text-xs font-medium text-[#3D475B] mb-1 block">Format</label>
          <select className="bm-input" value={summaryType} onChange={(e) => setSummaryType(e.target.value)}>
            {SUMMARY_TYPES.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
          </select>
        </div>
        <div className="md:col-span-3">
          <label className="text-xs font-medium text-[#3D475B] mb-1 block">Chapter (optional)</label>
          <select className="bm-input" value={chapterId} onChange={(e) => setChapterId(e.target.value)}>
            <option value="">Entire book</option>
            {(bookDetail?.chapters || []).map((ch: any) => (
              <option key={ch.id} value={ch.id}>Ch {ch.chapter_number}: {ch.title}</option>
            ))}
          </select>
        </div>
        <div className="md:col-span-2">
          <button onClick={generate} disabled={generating || !bookId} className="w-full bm-btn-amber py-2.5 text-sm flex items-center justify-center gap-1.5">
            {generating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />} Generate
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        <div className="bm-card p-4 space-y-2 h-fit max-h-[600px] overflow-y-auto">
          <div className="text-xs uppercase tracking-wider font-semibold text-[#6B7487] px-1 mb-2">Saved Summaries</div>
          {summaries.length === 0 ? (
            <p className="text-xs text-[#7A8294] px-1">No summaries generated yet.</p>
          ) : (
            summaries.map((s) => (
              <button
                key={s.id}
                onClick={() => { setSelected(s); setFlipped({}) }}
                className={`w-full text-left p-3 rounded-lg border text-xs transition ${
                  selected?.id === s.id ? 'bg-[#FDF3E4] border-[#EED4AD]' : 'bg-white border-[#ECE6DA] hover:border-[#CFC1A9]'
                }`}
              >
                <div className="font-semibold text-[#172033] line-clamp-2">{s.title}</div>
                <div className="text-[10.5px] font-mono text-[#965713] uppercase mt-1">{s.summary_type}</div>
              </button>
            ))
          )}
        </div>

        <div className="lg:col-span-3 bm-card p-6 space-y-4">
          {!selected ? (
            <div className="py-16 text-center">
              <FileText className="h-10 w-10 text-[#B46B1B] mx-auto mb-3 opacity-80" />
              <p className="font-editorial text-2xl text-[#172033]">Generate your first distillation</p>
              <p className="text-sm text-[#6B7487] mt-1">All quotations are extracted verbatim from real stored chunks.</p>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-[#ECE6DA]">
                <div>
                  <h2 className="font-editorial text-2xl text-[#172033]">{selected.title}</h2>
                  <p className="text-xs text-[#6B7487] font-mono mt-1">
                    Engine: {selected.provider_used} ({selected.model_used})
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={() => downloadAuthenticatedFile(`/summaries/${selected.id}/export?fmt=md`, `${selected.summary_type}_summary.md`)}
                    className="bm-btn-secondary px-3 py-1.5 text-xs flex items-center gap-1.5"
                  >
                    <Download className="h-3.5 w-3.5" /> Markdown
                  </button>
                  <button
                    onClick={() => downloadAuthenticatedFile(`/summaries/${selected.id}/export?fmt=pdf`, `${selected.summary_type}_summary.pdf`)}
                    className="bm-btn-primary px-3 py-1.5 text-xs flex items-center gap-1.5"
                  >
                    <Download className="h-3.5 w-3.5" /> PDF
                  </button>
                  <button onClick={() => remove(selected.id)} className="bm-btn-secondary px-2.5 py-1.5 text-xs text-red-700 border-red-200 hover:bg-red-50">
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              {selected.summary_type === 'flashcards' && cards.length > 0 ? (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {cards.map((c: any, idx: number) => {
                    const isFlip = Boolean(flipped[idx])
                    return (
                      <div
                        key={idx}
                        onClick={() => setFlipped((prev) => ({ ...prev, [idx]: !prev[idx] }))}
                        className={`rounded-xl border p-5 cursor-pointer transition min-h-[150px] flex flex-col justify-between ${
                          isFlip ? 'bg-[#172033] text-[#FAF8F4] border-[#172033]' : 'bg-[#FAF8F4] text-[#172033] border-[#E6DFD3] hover:border-[#B46B1B]'
                        }`}
                      >
                        <div className={`text-[10.5px] font-mono uppercase ${isFlip ? 'text-[#E3A85E]' : 'text-[#965713]'}`}>
                          Card {idx + 1} · {isFlip ? 'Answer (click to flip)' : 'Question (click to flip)'}
                        </div>
                        <p className="text-sm leading-relaxed my-3">{isFlip ? c.back : c.front}</p>
                        <div className={`text-[11px] ${isFlip ? 'text-[#B9C2D3]' : 'text-[#7A8294]'}`}>{c.location}</div>
                      </div>
                    )
                  })}
                </div>
              ) : (
                <MarkdownView content={selected.content_markdown} />
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
