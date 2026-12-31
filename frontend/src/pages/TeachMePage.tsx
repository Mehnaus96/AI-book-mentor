import React, { useEffect, useState } from 'react'
import { CheckCircle2, GraduationCap, Loader2, Sparkles } from 'lucide-react'
import { apiRequest } from '../lib/api'
import { MarkdownView } from '../components/MarkdownView'

const STAGES = [
  { num: 1, label: 'Simple Explanation' },
  { num: 2, label: 'Deep Explanation' },
  { num: 3, label: 'Real-World Example' },
  { num: 4, label: 'Test Understanding' },
  { num: 5, label: 'Practical Challenge' },
]

export function TeachMePage() {
  const [books, setBooks] = useState<any[]>([])
  const [sessions, setSessions] = useState<any[]>([])
  const [active, setActive] = useState<any>(null)
  const [bookId, setBookId] = useState<number>(0)
  const [topic, setTopic] = useState('')
  const [difficulty, setDifficulty] = useState('beginner')
  const [feedbackNote, setFeedbackNote] = useState('')
  const [quizAnswer, setQuizAnswer] = useState('')
  const [quizResult, setQuizResult] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([apiRequest<any[]>('/books'), apiRequest<any[]>('/teach/sessions')])
      .then(([b, s]) => {
        const ready = b.filter((x) => x.processing_status === 'completed')
        setBooks(ready)
        if (ready.length > 0) setBookId(ready[0].id)
        setSessions(s)
        if (s.length > 0) openSession(s[0].id)
      })
      .catch((e) => setError(e.message))
  }, [])

  const openSession = async (id: number) => {
    const s = await apiRequest(`/teach/sessions/${id}`)
    setActive(s)
    setQuizResult(s.quiz_attempts?.[0] || null)
  }

  const startSession = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!bookId || !topic.trim()) return
    setBusy(true); setError('')
    try {
      const s = await apiRequest('/teach/sessions', {
        method: 'POST',
        body: JSON.stringify({ book_id: bookId, topic: topic.trim(), difficulty }),
      })
      setActive(s)
      setSessions((prev) => [s, ...prev])
      setTopic('')
      setQuizResult(null)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const goStage = async (stageNum: number) => {
    if (!active || busy) return
    setBusy(true); setError('')
    try {
      const s = await apiRequest(`/teach/sessions/${active.id}/stage`, {
        method: 'POST',
        body: JSON.stringify({ stage: stageNum, difficulty: active.difficulty, feedback: feedbackNote || undefined }),
      })
      setActive(s)
      setFeedbackNote('')
    } catch (e: any) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const submitQuiz = async () => {
    if (!active || !quizAnswer.trim()) return
    setBusy(true); setError('')
    try {
      const res = await apiRequest(`/teach/sessions/${active.id}/quiz`, {
        method: 'POST',
        body: JSON.stringify({ user_answer: quizAnswer.trim() }),
      })
      setQuizResult(res)
      setActive((prev: any) => ({ ...prev, quiz_score: res.score }))
      setQuizAnswer('')
    } catch (e: any) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const markComplete = async () => {
    if (!active) return
    const s = await apiRequest(`/teach/sessions/${active.id}/complete`, { method: 'POST' })
    setActive(s)
    setSessions((prev) => prev.map((x) => (x.id === s.id ? s : x)))
  }

  const currentStageData = active?.stage_contents?.[String(active.current_stage)]

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs uppercase tracking-[0.16em] text-[#B46B1B] font-semibold mb-1">Guided Tutoring</p>
        <h1 className="font-editorial text-3xl font-medium text-[#172033]">Teach Me Mode</h1>
        <p className="text-sm text-[#5A6478] mt-1">Master any book concept across five adaptive stages with real source-grounded quizzes.</p>
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}

      {/* Launch New Session Bar */}
      <form onSubmit={startSession} className="bm-card p-5 grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
        <div className="md:col-span-4">
          <label className="text-xs font-medium text-[#3D475B] mb-1 block">Book</label>
          <select className="bm-input" value={bookId} onChange={(e) => setBookId(Number(e.target.value))}>
            {books.length === 0 && <option value={0}>Upload a book first</option>}
            {books.map((b) => <option key={b.id} value={b.id}>{b.title}</option>)}
          </select>
        </div>
        <div className="md:col-span-4">
          <label className="text-xs font-medium text-[#3D475B] mb-1 block">Topic or concept</label>
          <input className="bm-input" value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="e.g., habit loop, attention residue..." required />
        </div>
        <div className="md:col-span-2">
          <label className="text-xs font-medium text-[#3D475B] mb-1 block">Difficulty</label>
          <select className="bm-input" value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
            <option value="beginner">Beginner</option>
            <option value="intermediate">Intermediate</option>
            <option value="advanced">Advanced</option>
          </select>
        </div>
        <div className="md:col-span-2">
          <button type="submit" disabled={busy || !bookId} className="w-full bm-btn-amber py-2.5 text-sm flex items-center justify-center gap-1.5">
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />} Start
          </button>
        </div>
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Session History */}
        <div className="bm-card p-4 space-y-2 h-fit">
          <div className="text-xs uppercase tracking-wider font-semibold text-[#6B7487] px-1 mb-2">Learning Sessions</div>
          {sessions.length === 0 ? (
            <p className="text-xs text-[#7A8294] px-1">Start your first topic above.</p>
          ) : (
            sessions.map((s) => (
              <button
                key={s.id}
                onClick={() => openSession(s.id)}
                className={`w-full text-left p-3 rounded-lg border text-xs transition ${
                  active?.id === s.id ? 'bg-[#FDF3E4] border-[#EED4AD]' : 'bg-white border-[#ECE6DA] hover:border-[#CFC1A9]'
                }`}
              >
                <div className="flex items-center justify-between gap-2 font-semibold text-[#172033]">
                  <span className="truncate">{s.topic}</span>
                  {s.status === 'completed' && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />}
                </div>
                <div className="text-[#6B7487] truncate mt-0.5">{s.book_title}</div>
                <div className="flex justify-between mt-1.5 text-[11px] font-mono text-[#965713]">
                  <span>Stage {s.current_stage}/5</span>
                  {s.quiz_score !== null && s.quiz_score !== undefined && <span>Quiz {s.quiz_score}%</span>}
                </div>
              </button>
            ))
          )}
        </div>

        {/* Active 5-Stage Tutor */}
        <div className="lg:col-span-3 bm-card p-6 space-y-5">
          {!active ? (
            <div className="py-16 text-center">
              <GraduationCap className="h-10 w-10 text-[#B46B1B] mx-auto mb-3 opacity-80" />
              <h2 className="font-editorial text-2xl text-[#172033]">Select a book & topic to begin</h2>
              <p className="text-sm text-[#6B7487] mt-1">We'll walk you from simple intuition to active recall and practical application.</p>
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="font-editorial text-2xl text-[#172033]">{active.topic}</h2>
                  <p className="text-xs text-[#6B7487]">{active.book_title} · Difficulty: <span className="capitalize font-medium">{active.difficulty}</span></p>
                </div>
                {active.status === 'completed' ? (
                  <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-1.5 rounded-full">
                    <CheckCircle2 className="h-4 w-4" /> Topic Mastered
                  </span>
                ) : (
                  <button onClick={markComplete} className="bm-btn-secondary px-3.5 py-1.5 text-xs">Mark Topic Completed</button>
                )}
              </div>

              {/* 5-Stage Stepper */}
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                {STAGES.map((st) => {
                  const done = Boolean(active.stage_contents?.[String(st.num)])
                  const cur = active.current_stage === st.num
                  return (
                    <button
                      key={st.num}
                      onClick={() => goStage(st.num)}
                      disabled={busy}
                      className={`p-2.5 rounded-xl border text-left transition ${
                        cur
                          ? 'bg-[#172033] text-white border-[#172033]'
                          : done
                          ? 'bg-[#FDF3E4] text-[#172033] border-[#EED4AD]'
                          : 'bg-[#FAF8F4] text-[#5A6478] border-[#E6DFD3] hover:border-[#CFC1A9]'
                      }`}
                    >
                      <div className={`text-[10px] font-mono ${cur ? 'text-[#E3A85E]' : 'text-[#965713]'}`}>STAGE {st.num}</div>
                      <div className="text-[11.5px] font-medium leading-tight mt-0.5">{st.label}</div>
                    </button>
                  )
                })}
              </div>

              {/* Stage Content */}
              <div className="rounded-xl border border-[#E6DFD3] bg-[#FCFBF8] p-5 min-h-[180px]">
                {busy ? (
                  <div className="flex items-center gap-2 text-sm text-[#6B7487]">
                    <Loader2 className="h-4 w-4 animate-spin text-[#B46B1B]" /> Generating stage content from your book...
                  </div>
                ) : currentStageData ? (
                  <MarkdownView content={currentStageData.content} />
                ) : null}
              </div>

              {/* Stage 4 Interactive Quiz */}
              {active.current_stage === 4 && (
                <div className="rounded-xl border border-[#EED4AD] bg-[#FDF8F0] p-5 space-y-3">
                  <div className="text-xs uppercase tracking-wider font-semibold text-[#965713]">Submit Your Answer</div>
                  <textarea
                    className="bm-input"
                    rows={3}
                    value={quizAnswer}
                    onChange={(e) => setQuizAnswer(e.target.value)}
                    placeholder="Explain in your own words based on what you learned..."
                  />
                  <button onClick={submitQuiz} disabled={busy || !quizAnswer.trim()} className="bm-btn-amber px-4 py-2 text-sm">
                    Evaluate My Answer
                  </button>

                  {quizResult && (
                    <div className={`rounded-lg p-3.5 text-sm border ${quizResult.is_correct ? 'bg-emerald-50 border-emerald-200 text-emerald-900' : 'bg-amber-50 border-amber-200 text-amber-900'}`}>
                      <div className="font-semibold mb-1">Score: {quizResult.score}% · {quizResult.is_correct ? 'Strong understanding' : 'Needs review'}</div>
                      <MarkdownView content={quizResult.feedback} />
                    </div>
                  )}
                </div>
              )}

              {/* Adaptive Feedback & Next Stage */}
              <div className="flex flex-col sm:flex-row gap-3 pt-2 border-t border-[#ECE6DA]">
                <input
                  className="bm-input flex-1"
                  placeholder="Optional feedback to adapt next explanation (e.g., 'give a simpler analogy')"
                  value={feedbackNote}
                  onChange={(e) => setFeedbackNote(e.target.value)}
                />
                {active.current_stage < 5 ? (
                  <button onClick={() => goStage(active.current_stage + 1)} disabled={busy} className="bm-btn-primary px-5 py-2 text-sm shrink-0">
                    Next: Stage {active.current_stage + 1}
                  </button>
                ) : (
                  <button onClick={markComplete} className="bm-btn-amber px-5 py-2 text-sm shrink-0">
                    Complete Session
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
