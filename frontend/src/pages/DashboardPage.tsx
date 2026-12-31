import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  BookOpen,
  FileText,
  GraduationCap,
  Library,
  MessageSquareText,
  Sparkles,
  Upload,
} from 'lucide-react'
import { apiRequest } from '../lib/api'
import { useAuth } from '../context/AuthContext'

export function DashboardPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    apiRequest('/dashboard')
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="space-y-6 animate-pulse">
        <div className="h-10 w-72 bg-[#EDE7DC] rounded-lg" />
        <div className="h-24 w-full bg-[#EDE7DC] rounded-2xl" />
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => <div key={i} className="h-28 bg-[#EDE7DC] rounded-xl" />)}
        </div>
      </div>
    )
  }

  if (error) {
    return <div className="bm-card p-6 text-red-700 bg-red-50 border-red-200">{error}</div>
  }

  const stats = data.stats
  const firstName = (user?.full_name || 'Reader').split(' ')[0]

  return (
    <div className="space-y-7">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.16em] text-[#B46B1B] font-semibold mb-1.5">
            Personal Reading Desk
          </p>
          <h1 className="font-editorial text-3xl lg:text-[34px] font-medium text-[#172033] leading-tight">
            Welcome back, {firstName}.
          </h1>
          <p className="text-sm text-[#5A6478] mt-1">
            Engine: <span className="font-mono text-xs bg-[#F3EFE7] border border-[#E6DFD3] px-1.5 py-0.5 rounded text-[#172033]">
              {data.active_llm_provider} · {data.active_llm_model}
            </span>
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button onClick={() => navigate('/library')} className="bm-btn-primary px-4 py-2 text-sm flex items-center gap-2">
            <Upload className="h-4 w-4" /> Upload Book
          </button>
          <button onClick={() => navigate('/assistant')} className="bm-btn-secondary px-4 py-2 text-sm flex items-center gap-2">
            <MessageSquareText className="h-4 w-4 text-[#B46B1B]" /> Ask Your Books
          </button>
        </div>
      </div>

      {/* Evidence-based Daily Learning Insight */}
      <div className="rounded-2xl bg-[#FDF8F0] border border-[#EED4AD] px-6 py-5 flex items-start gap-4">
        <div className="h-10 w-10 rounded-xl bg-[#B46B1B] text-white flex items-center justify-center shrink-0 mt-0.5">
          <Sparkles className="h-5 w-5" />
        </div>
        <div>
          <div className="text-[11px] uppercase tracking-[0.15em] font-semibold text-[#965713] mb-1">
            Daily Learning Insight
          </div>
          <p className="font-editorial text-[17.5px] leading-relaxed text-[#172033]">
            {data.daily_insight}
          </p>
        </div>
      </div>

      {/* Key Metrics */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Library Books', value: stats.total_books, sub: `${stats.completed_books} indexed` },
          { label: 'Learning Sessions', value: stats.learning_sessions, sub: `${stats.completed_sessions} completed` },
          { label: 'Questions Asked', value: stats.questions_asked, sub: 'RAG conversations' },
          {
            label: 'Reading Progress',
            value: `${stats.avg_reading_progress}%`,
            sub: stats.avg_quiz_score !== null ? `Avg quiz: ${stats.avg_quiz_score}%` : `${stats.weekly_actions} actions (7d)`,
          },
        ].map((m) => (
          <div key={m.label} className="bm-card px-5 py-4">
            <div className="text-xs font-medium text-[#6B7487] mb-2">{m.label}</div>
            <div className="font-editorial text-3xl text-[#172033] leading-none mb-1.5">{m.value}</div>
            <div className="text-xs text-[#858D9D]">{m.sub}</div>
          </div>
        ))}
      </div>

      {/* Quick Actions Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          { label: 'Ask your books', desc: 'Grounded Q&A with citations', icon: MessageSquareText, to: '/assistant' },
          { label: 'Upload a book', desc: 'PDF, EPUB, TXT or Markdown', icon: Upload, to: '/library' },
          { label: 'Generate a summary', desc: 'Takeaways, quotes & flashcards', icon: FileText, to: '/summaries' },
          { label: 'Start a learning session', desc: '5-stage adaptive tutoring', icon: GraduationCap, to: '/teach' },
        ].map((qa) => (
          <button
            key={qa.label}
            onClick={() => navigate(qa.to)}
            className="bm-card px-4 py-3.5 text-left hover:border-[#D9C7AB] transition flex items-center gap-3 group"
          >
            <div className="h-9 w-9 rounded-lg bg-[#F5F0E6] border border-[#E6DFD3] flex items-center justify-center shrink-0 group-hover:bg-[#FDF3E4] transition">
              <qa.icon className="h-4 w-4 text-[#B46B1B]" />
            </div>
            <div className="min-w-0">
              <div className="text-[13.5px] font-semibold text-[#172033]">{qa.label}</div>
              <div className="text-[11.5px] text-[#6B7487] truncate">{qa.desc}</div>
            </div>
          </button>
        ))}
      </div>

      {/* Main Two-Column Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Recently Accessed Books */}
        <div className="lg:col-span-2 bm-card p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-editorial text-xl text-[#172033]">Recently Accessed Books</h2>
            <button onClick={() => navigate('/library')} className="text-xs font-medium text-[#B46B1B] hover:underline flex items-center gap-1">
              Open Library <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
          {data.recent_books.length === 0 ? (
            <div className="bm-card-subtle p-8 text-center">
              <Library className="h-8 w-8 text-[#B46B1B] mx-auto mb-2.5 opacity-80" />
              <p className="text-sm font-medium text-[#172033]">No books uploaded yet</p>
              <p className="text-xs text-[#6B7487] mt-1 mb-4">Upload your own file or import the curated starter study guides in My Library.</p>
              <button onClick={() => navigate('/library')} className="bm-btn-primary px-4 py-2 text-xs">Go to My Library</button>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
              {data.recent_books.map((b: any) => (
                <div
                  key={b.id}
                  onClick={() => navigate(`/library?book=${b.id}`)}
                  className="rounded-xl border border-[#E8E2D6] p-4 hover:border-[#CFC1A9] transition cursor-pointer flex gap-3.5 bg-[#FCFAF6]"
                >
                  <div
                    className="w-12 h-16 rounded-md shrink-0 flex items-end p-1.5 shadow-sm"
                    style={{ backgroundColor: b.cover_color || '#1E293B' }}
                  >
                    <BookOpen className="h-4 w-4 text-white/75" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-semibold text-[#172033] truncate">{b.title}</div>
                    <div className="text-xs text-[#6B7487] truncate">{b.author}</div>
                    <div className="flex items-center gap-2 mt-2 text-[11px] text-[#7A8294]">
                      <span className="uppercase font-mono">{b.file_format}</span>
                      <span>·</span>
                      <span>{b.chapter_count} ch.</span>
                      <span>·</span>
                      <span>{b.reading_progress_pct}%</span>
                    </div>
                    <div className="h-1.5 rounded-full bg-[#ECE6DA] mt-2 overflow-hidden">
                      <div className="h-full bg-[#B46B1B] rounded-full" style={{ width: `${Math.min(100, b.reading_progress_pct)}%` }} />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Recently explored topics */}
          {data.recent_topics.length > 0 && (
            <div className="mt-6 pt-5 border-t border-[#ECE6DA]">
              <div className="text-xs font-medium text-[#6B7487] mb-2.5">Recently Explored Concepts</div>
              <div className="flex flex-wrap gap-2">
                {data.recent_topics.map((t: string) => (
                  <button
                    key={t}
                    onClick={() => navigate(`/knowledge?q=${encodeURIComponent(t)}`)}
                    className="px-2.5 py-1 rounded-full text-xs bg-[#F3EFE7] border border-[#E6DFD3] text-[#2F394D] hover:border-[#B46B1B] transition"
                  >
                    {t}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right Stack: Continue Learning & Recent Conversations */}
        <div className="space-y-6">
          <div className="bm-card p-5">
            <h2 className="font-editorial text-lg text-[#172033] mb-3">Continue Learning</h2>
            {data.continue_learning.length === 0 ? (
              <p className="text-xs text-[#6B7487]">Start a guided 5-stage Teach Me session to track mastery here.</p>
            ) : (
              <div className="space-y-2.5">
                {data.continue_learning.map((s: any) => (
                  <div
                    key={s.id}
                    onClick={() => navigate('/teach')}
                    className="p-3 rounded-lg bg-[#FAF8F4] border border-[#E8E2D6] hover:border-[#CFC1A9] cursor-pointer transition"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium text-[#172033] truncate">{s.topic}</span>
                      <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-[#FDF3E4] text-[#965713]">
                        {s.current_stage}/5
                      </span>
                    </div>
                    <div className="text-xs text-[#6B7487] truncate mt-0.5">{s.book_title} · {s.difficulty}</div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="bm-card p-5">
            <h2 className="font-editorial text-lg text-[#172033] mb-3">Recent Conversations</h2>
            {data.recent_conversations.length === 0 ? (
              <p className="text-xs text-[#6B7487]">No AI Book Assistant conversations yet.</p>
            ) : (
              <div className="space-y-2">
                {data.recent_conversations.map((c: any) => (
                  <div
                    key={c.id}
                    onClick={() => navigate('/assistant')}
                    className="p-2.5 rounded-lg hover:bg-[#F5F1E9] cursor-pointer transition flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="text-sm font-medium text-[#172033] truncate">{c.title}</div>
                      <div className="text-[11px] text-[#7A8294]">{c.message_count} messages · {c.scope_mode}</div>
                    </div>
                    <ArrowRight className="h-3.5 w-3.5 text-[#9AA2B1] shrink-0" />
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Personalized Recommendations */}
      <div className="bm-card p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="font-editorial text-xl text-[#172033]">Recommended For You</h2>
          <button onClick={() => navigate('/recommendations')} className="text-xs font-medium text-[#B46B1B] hover:underline flex items-center gap-1">
            Explore All <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {data.recommendations.slice(0, 3).map((rec: any) => (
            <div key={rec.candidate_key} className="rounded-xl border border-[#E6DFD3] p-4 bg-[#FCFAF6] flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <span className="text-[10.5px] uppercase tracking-wider font-medium text-[#965713]">{rec.category}</span>
                  <span className="text-[11px] font-mono text-[#6B7487]">{Math.round(rec.score * 100)}% match</span>
                </div>
                <div className="font-editorial text-[18px] text-[#172033] leading-snug">{rec.title}</div>
                <div className="text-xs text-[#6B7487] mb-2">{rec.author}</div>
                <p className="text-xs text-[#4A5568] leading-relaxed">{rec.reason}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
