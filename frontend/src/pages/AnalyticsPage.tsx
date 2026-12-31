import { useEffect, useState } from 'react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Loader2 } from 'lucide-react'
import { apiRequest } from '../lib/api'

export function AnalyticsPage() {
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    apiRequest('/analytics')
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="py-20 flex justify-center">
        <Loader2 className="h-6 w-6 animate-spin text-[#B46B1B]" />
      </div>
    )
  }

  if (error) {
    return <div className="bm-card p-6 text-red-700 bg-red-50">{error}</div>
  }

  const m = data.metrics

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs uppercase tracking-[0.16em] text-[#B46B1B] font-semibold mb-1">Measured Progress</p>
        <h1 className="font-editorial text-3xl font-medium text-[#172033]">Learning Analytics</h1>
        <p className="text-sm text-[#5A6478] mt-1">Every metric below is queried directly from persisted database events — zero simulated or placeholder numbers.</p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Books Uploaded', value: m.books_uploaded, sub: `${m.total_chunks_indexed} chunks indexed` },
          { label: 'Topics Explored', value: m.topics_explored, sub: `${m.topics_mastered} mastered` },
          { label: 'Questions Asked', value: m.questions_asked, sub: `${m.summaries_generated} summaries built` },
          { label: 'Quiz Performance', value: m.avg_quiz_score !== null ? `${m.avg_quiz_score}%` : '—', sub: `${m.quiz_attempts} attempt(s)` },
        ].map((card) => (
          <div key={card.label} className="bm-card px-5 py-4">
            <div className="text-xs text-[#6B7487] mb-2">{card.label}</div>
            <div className="font-editorial text-3xl text-[#172033] leading-none mb-1.5">{card.value}</div>
            <div className="text-xs text-[#858D9D]">{card.sub}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bm-card p-6">
          <h2 className="font-editorial text-xl text-[#172033] mb-4">14-Day Learning Activity</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.weekly_activity}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ECE6DA" />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#6B7487' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#6B7487' }} />
                <Tooltip />
                <Area type="monotone" dataKey="actions" stroke="#B46B1B" fill="#FDF3E4" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bm-card p-6">
          <h2 className="font-editorial text-xl text-[#172033] mb-4">Categories Explored</h2>
          {data.categories_explored.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-sm text-[#7A8294]">Upload books to populate category distribution.</div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.categories_explored} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#ECE6DA" />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: '#6B7487' }} />
                  <YAxis dataKey="category" type="category" width={130} tick={{ fontSize: 11, fill: '#172033' }} />
                  <Tooltip />
                  <Bar dataKey="books" fill="#172033" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bm-card p-6">
          <h2 className="font-editorial text-xl text-[#172033] mb-4">Quiz Score Trend</h2>
          {data.quiz_trend.length === 0 ? (
            <div className="h-48 flex items-center justify-center text-sm text-[#7A8294]">Complete Stage 4 quizzes in Teach Me Mode to track scores.</div>
          ) : (
            <div className="h-48">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.quiz_trend}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#ECE6DA" />
                  <XAxis dataKey="topic" tick={{ fontSize: 10, fill: '#6B7487' }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#6B7487' }} />
                  <Tooltip />
                  <Bar dataKey="score" fill="#B46B1B" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="bm-card p-6">
          <h2 className="font-editorial text-xl text-[#172033] mb-4">Recent Recorded Events</h2>
          {data.recent_events.length === 0 ? (
            <p className="text-sm text-[#7A8294]">No activity events recorded yet.</p>
          ) : (
            <div className="space-y-2 max-h-56 overflow-y-auto">
              {data.recent_events.map((ev: any) => (
                <div key={ev.id} className="flex items-center justify-between text-xs py-2 border-b border-[#F2ECE1] last:border-0">
                  <div>
                    <span className="font-mono text-[#965713]">{ev.event_type}</span>
                    {ev.topic && <span className="text-[#4A5568] ml-2">· {ev.topic}</span>}
                  </div>
                  <span className="text-[#8A92A2] shrink-0">{new Date(ev.created_at).toLocaleDateString()}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
