import { useEffect, useState } from 'react'
import { Bookmark, Check, Info, Loader2, Star, ThumbsDown, ThumbsUp } from 'lucide-react'
import { apiRequest } from '../lib/api'

export function RecommendationsPage() {
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = async () => {
    setLoading(true)
    try {
      const res = await apiRequest('/recommendations?limit=12')
      setData(res)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const sendFeedback = async (rec: any, feedbackType: string, rating?: number) => {
    try {
      await apiRequest('/recommendations/feedback', {
        method: 'POST',
        body: JSON.stringify({
          candidate_key: rec.candidate_key,
          book_id: rec.book_id,
          feedback_type: feedbackType,
          rating,
        }),
      })
      await load()
    } catch (e: any) {
      setError(e.message)
    }
  }

  if (loading && !data) {
    return (
      <div className="py-20 flex justify-center">
        <Loader2 className="h-6 w-6 animate-spin text-[#B46B1B]" />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs uppercase tracking-[0.16em] text-[#B46B1B] font-semibold mb-1">Discovery Engine</p>
        <h1 className="font-editorial text-3xl font-medium text-[#172033]">Personalized Recommendations</h1>
        <p className="text-sm text-[#5A6478] mt-1">Hybrid ranking combining embedding similarity, category metadata, explored concepts, and explicit feedback.</p>
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}

      {/* Honest Collaborative Filtering Status Banner */}
      {data?.collaborative_status && (
        <div className={`rounded-xl border px-5 py-3.5 flex items-start gap-3 text-sm ${
          data.collaborative_status.active ? 'bg-emerald-50 border-emerald-200 text-emerald-900' : 'bg-[#FDF8F0] border-[#EED4AD] text-[#5C4018]'
        }`}>
          <Info className="h-4 w-4 shrink-0 mt-0.5" />
          <div>
            <div className="font-semibold text-xs uppercase tracking-wider mb-0.5">
              Collaborative Filtering: {data.collaborative_status.active ? 'Active' : 'Standby (Honest Reporting)'}
            </div>
            <p className="text-xs leading-relaxed">{data.collaborative_status.reason}</p>
            <div className="flex flex-wrap gap-3 mt-1.5 text-[11px] font-mono opacity-85">
              <span>Books: {data.profile_signals_used.books_count}</span>
              <span>Concepts: {data.profile_signals_used.concepts_count}</span>
              <span>Sessions: {data.profile_signals_used.sessions_count}</span>
              <span>Interests: {data.profile_signals_used.interests_count}</span>
              <span>Feedback: {data.profile_signals_used.feedback_count}</span>
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {(data?.recommendations || []).map((rec: any) => {
          const fb = rec.user_feedback || {}
          const bd = rec.score_breakdown || {}
          return (
            <div key={rec.candidate_key} className="bm-card p-5 flex flex-col justify-between gap-4">
              <div>
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <div className="flex items-center gap-2">
                    <span className="text-[10.5px] uppercase tracking-wider font-semibold text-[#965713]">{rec.category}</span>
                    <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#F3EFE7] text-[#5A6478]">
                      {rec.source_type === 'library_book' ? 'In Library' : 'Catalog'}
                    </span>
                  </div>
                  <span className="font-mono text-xs font-semibold text-[#172033]">{Math.round(rec.score * 100)}%</span>
                </div>

                <h3 className="font-editorial text-xl text-[#172033]">{rec.title}</h3>
                <div className="text-xs text-[#6B7487] mb-2">{rec.author}</div>
                <p className="text-xs text-[#4A5568] leading-relaxed mb-3">{rec.description}</p>

                <div className="rounded-lg bg-[#FAF8F4] border border-[#ECE6DA] px-3 py-2 text-xs text-[#2F394D]">
                  {rec.reason}
                </div>

                {/* Transparent Hybrid Score Breakdown */}
                <div className="grid grid-cols-4 gap-2 mt-3 text-[10px] font-mono text-[#6B7487]">
                  <div>Emb {Math.round((bd.embedding_sim || 0) * 100)}%</div>
                  <div>Meta {Math.round((bd.metadata_match || 0) * 100)}%</div>
                  <div>Topic {Math.round((bd.content_sim || 0) * 100)}%</div>
                  <div>FB {bd.user_feedback_boost >= 0 ? '+' : ''}{Math.round((bd.user_feedback_boost || 0) * 100)}%</div>
                </div>
              </div>

              <div className="pt-3 border-t border-[#EFEAE0] flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => sendFeedback(rec, 'like')}
                    className={`p-1.5 rounded-lg border text-xs flex items-center gap-1 transition ${
                      fb.liked ? 'bg-emerald-50 border-emerald-300 text-emerald-700' : 'border-[#E6DFD3] text-[#5A6478] hover:border-[#B46B1B]'
                    }`}
                    title="Like"
                  >
                    <ThumbsUp className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => sendFeedback(rec, 'dislike')}
                    className={`p-1.5 rounded-lg border text-xs flex items-center gap-1 transition ${
                      fb.disliked ? 'bg-red-50 border-red-300 text-red-700' : 'border-[#E6DFD3] text-[#5A6478] hover:border-red-300'
                    }`}
                    title="Dislike"
                  >
                    <ThumbsDown className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => sendFeedback(rec, 'save')}
                    className={`px-2 py-1.5 rounded-lg border text-[11px] flex items-center gap-1 transition ${
                      fb.saved ? 'bg-[#FDF3E4] border-[#B46B1B] text-[#7E4912]' : 'border-[#E6DFD3] text-[#5A6478]'
                    }`}
                  >
                    <Bookmark className="h-3 w-3" /> Save
                  </button>
                  <button
                    onClick={() => sendFeedback(rec, 'mark_read')}
                    className={`px-2 py-1.5 rounded-lg border text-[11px] flex items-center gap-1 transition ${
                      fb.read ? 'bg-[#172033] border-[#172033] text-white' : 'border-[#E6DFD3] text-[#5A6478]'
                    }`}
                  >
                    <Check className="h-3 w-3" /> Read
                  </button>
                </div>

                <div className="flex items-center gap-0.5">
                  {[1, 2, 3, 4, 5].map((star) => (
                    <button key={star} onClick={() => sendFeedback(rec, 'rate', star)} title={`Rate ${star}/5`}>
                      <Star
                        className={`h-3.5 w-3.5 ${
                          (fb.rating || 0) >= star ? 'fill-[#B46B1B] text-[#B46B1B]' : 'text-[#CFC4B0]'
                        }`}
                      />
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
