import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { GitCompare, Loader2, Network, Search } from 'lucide-react'
import { apiRequest } from '../lib/api'
import { MarkdownView } from '../components/MarkdownView'

export function KnowledgeExplorerPage() {
  const [searchParams] = useSearchParams()
  const [graph, setGraph] = useState<any>({ nodes: [], edges: [], shared_concepts: [] })
  const [books, setBooks] = useState<any[]>([])
  const [query, setQuery] = useState(searchParams.get('q') || '')
  const [selectedNode, setSelectedNode] = useState<any>(null)
  const [cmpTopic, setCmpTopic] = useState('habit')
  const [cmpBooks, setCmpBooks] = useState<number[]>([])
  const [cmpResult, setCmpResult] = useState<any>(null)
  const [comparing, setComparing] = useState(false)
  const [error, setError] = useState('')

  const loadGraph = async (q = query) => {
    try {
      const qs = q.trim() ? `?search=${encodeURIComponent(q.trim())}` : ''
      const [g, b] = await Promise.all([apiRequest(`/knowledge/graph${qs}`), apiRequest<any[]>('/books')])
      setGraph(g)
      const ready = b.filter((x) => x.processing_status === 'completed')
      setBooks(ready)
      if (cmpBooks.length === 0 && ready.length >= 2) {
        setCmpBooks([ready[0].id, ready[1].id])
      }
    } catch (e: any) {
      setError(e.message)
    }
  }

  useEffect(() => {
    loadGraph()
  }, [])

  const runCompare = async () => {
    if (cmpBooks.length < 2 || !cmpTopic.trim()) return
    setComparing(true); setError('')
    try {
      const res = await apiRequest('/knowledge/compare', {
        method: 'POST',
        body: JSON.stringify({ topic: cmpTopic.trim(), book_ids: cmpBooks }),
      })
      setCmpResult(res)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setComparing(false)
    }
  }

  // Deterministic clean layered SVG layout (books left/center, categories top, concepts outer arc)
  const layout = useMemo(() => {
    const W = 820, H = 430
    const nodes = graph.nodes || []
    const bookNodes = nodes.filter((n: any) => n.type === 'book')
    const catNodes = nodes.filter((n: any) => n.type === 'category')
    const conceptNodes = nodes.filter((n: any) => n.type === 'concept')

    const pos: Record<string, { x: number; y: number }> = {}
    bookNodes.forEach((n: any, i: number) => {
      const angle = (i / Math.max(1, bookNodes.length)) * Math.PI * 2 - Math.PI / 2
      const r = bookNodes.length === 1 ? 0 : 95
      pos[n.id] = { x: W / 2 + Math.cos(angle) * r, y: H / 2 + Math.sin(angle) * (r * 0.72) }
    })
    catNodes.forEach((n: any, i: number) => {
      const x = ((i + 1) / (catNodes.length + 1)) * (W - 120) + 60
      pos[n.id] = { x, y: 42 }
    })
    conceptNodes.forEach((n: any, i: number) => {
      const angle = (i / Math.max(1, conceptNodes.length)) * Math.PI * 2
      const rx = 315, ry = 152
      pos[n.id] = { x: W / 2 + Math.cos(angle) * rx, y: H / 2 + 12 + Math.sin(angle) * ry }
    })
    return { W, H, pos }
  }, [graph.nodes])

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs uppercase tracking-[0.16em] text-[#B46B1B] font-semibold mb-1">Concept Graph</p>
        <h1 className="font-editorial text-3xl font-medium text-[#172033]">Knowledge Explorer</h1>
        <p className="text-sm text-[#5A6478] mt-1">Explore concepts extracted across your uploaded books, spot overlaps, and compare authors' perspectives side by side.</p>
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}

      {/* Search */}
      <div className="bm-card p-4 flex gap-3">
        <div className="relative flex-1">
          <Search className="h-4 w-4 text-[#8A92A2] absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            className="bm-input pl-9"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && loadGraph(query)}
            placeholder="Filter concepts or books (e.g., habit, attention, injection)..."
          />
        </div>
        <button onClick={() => loadGraph(query)} className="bm-btn-primary px-5 py-2 text-sm">Explore</button>
      </div>

      {/* Interactive SVG Graph + Selected Node Details */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 bm-card p-4 overflow-x-auto">
          {graph.nodes.length === 0 ? (
            <div className="py-20 text-center">
              <Network className="h-10 w-10 text-[#B46B1B] mx-auto mb-3 opacity-80" />
              <p className="font-editorial text-xl text-[#172033]">No indexed concepts yet</p>
              <p className="text-xs text-[#6B7487] mt-1">Upload books in My Library to generate your concept graph automatically.</p>
            </div>
          ) : (
            <svg viewBox={`0 0 ${layout.W} ${layout.H}`} className="w-full min-w-[600px] h-auto">
              {(graph.edges || []).map((e: any, idx: number) => {
                const a = layout.pos[e.source]
                const b = layout.pos[e.target]
                if (!a || !b) return null
                const active = selectedNode && (selectedNode.id === e.source || selectedNode.id === e.target)
                return (
                  <line
                    key={idx}
                    x1={a.x}
                    y1={a.y}
                    x2={b.x}
                    y2={b.y}
                    stroke={active ? '#B46B1B' : e.type === 'belongs_to' ? '#D6CFC2' : '#E3DBCC'}
                    strokeWidth={active ? 2 : 1.1}
                    strokeOpacity={active ? 0.9 : 0.7}
                  />
                )
              })}

              {(graph.nodes || []).map((n: any) => {
                const p = layout.pos[n.id]
                if (!p) return null
                const isSel = selectedNode?.id === n.id
                const fill = n.type === 'book' ? '#172033' : n.type === 'category' ? '#B46B1B' : n.shared ? '#FDF3E4' : '#FFFFFF'
                const stroke = isSel ? '#B46B1B' : n.type === 'concept' ? (n.shared ? '#B46B1B' : '#CFC4B0') : 'none'
                const textColor = n.type === 'book' || n.type === 'category' ? '#FFFFFF' : '#172033'
                const label = n.label.length > 20 ? n.label.slice(0, 19) + '…' : n.label
                const rx = n.type === 'book' ? 68 : n.type === 'category' ? 58 : 54
                const ry = n.type === 'book' ? 18 : 13
                return (
                  <g
                    key={n.id}
                    transform={`translate(${p.x}, ${p.y})`}
                    onClick={() => setSelectedNode(n)}
                    className="cursor-pointer"
                  >
                    <rect x={-rx} y={-ry} width={rx * 2} height={ry * 2} rx={ry} fill={fill} stroke={stroke} strokeWidth={isSel ? 2.5 : 1} />
                    <text textAnchor="middle" dominantBaseline="central" fill={textColor} fontSize={n.type === 'book' ? 11 : 10} fontWeight={n.type === 'book' || n.shared ? 600 : 500}>
                      {label}
                    </text>
                  </g>
                )
              })}
            </svg>
          )}
        </div>

        <div className="bm-card p-5 space-y-4">
          <h2 className="font-editorial text-lg text-[#172033]">Node Inspector</h2>
          {selectedNode ? (
            <div className="rounded-lg bg-[#FAF8F4] border border-[#E6DFD3] p-4 space-y-1.5">
              <div className="text-[10.5px] uppercase tracking-wider font-mono text-[#965713]">{selectedNode.type}</div>
              <div className="font-editorial text-xl text-[#172033]">{selectedNode.label}</div>
              <div className="text-xs text-[#6B7487]">{selectedNode.subtitle}</div>
              {selectedNode.type === 'concept' && (
                <button
                  onClick={() => setCmpTopic(selectedNode.label)}
                  className="mt-2 bm-btn-secondary px-3 py-1.5 text-xs"
                >
                  Use in Cross-Book Compare
                </button>
              )}
            </div>
          ) : (
            <p className="text-xs text-[#6B7487]">Click any book, category, or concept node in the graph to inspect connections.</p>
          )}

          <div className="pt-3 border-t border-[#EFEAE0]">
            <div className="text-xs font-semibold uppercase tracking-wider text-[#5A6478] mb-2">Shared Cross-Book Concepts</div>
            {graph.shared_concepts?.length === 0 ? (
              <p className="text-xs text-[#7A8294]">Upload multiple books to discover overlapping concepts automatically.</p>
            ) : (
              <div className="space-y-2 max-h-56 overflow-y-auto">
                {graph.shared_concepts.map((sc: any) => (
                  <button
                    key={sc.normalized}
                    onClick={() => setCmpTopic(sc.concept)}
                    className="w-full text-left p-2.5 rounded-lg bg-[#FDF8F0] border border-[#EED4AD] hover:border-[#B46B1B] transition"
                  >
                    <div className="text-xs font-semibold text-[#172033]">{sc.concept}</div>
                    <div className="text-[11px] text-[#7E4912]">{sc.books.map((b: any) => b.title).join(' · ')}</div>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Multi-Book Perspective Comparison */}
      <div className="bm-card p-6 space-y-4">
        <div className="flex items-center gap-2">
          <GitCompare className="h-5 w-5 text-[#B46B1B]" />
          <h2 className="font-editorial text-xl text-[#172033]">Compare Authors' Perspectives</h2>
        </div>

        <div className="flex flex-col md:flex-row gap-3">
          <input className="bm-input md:w-72" value={cmpTopic} onChange={(e) => setCmpTopic(e.target.value)} placeholder="Topic to compare..." />
          <div className="flex-1 flex flex-wrap gap-1.5 items-center">
            {books.map((b) => {
              const sel = cmpBooks.includes(b.id)
              return (
                <button
                  key={b.id}
                  onClick={() => setCmpBooks((prev) => (prev.includes(b.id) ? prev.filter((x) => x !== b.id) : [...prev, b.id]))}
                  className={`px-2.5 py-1 rounded-full text-xs border transition ${
                    sel ? 'bg-[#172033] text-white border-[#172033]' : 'bg-white border-[#E6DFD3] text-[#4A5568]'
                  }`}
                >
                  {b.title}
                </button>
              )
            })}
          </div>
          <button onClick={runCompare} disabled={comparing || cmpBooks.length < 2} className="bm-btn-amber px-5 py-2 text-sm flex items-center gap-1.5 shrink-0">
            {comparing ? <Loader2 className="h-4 w-4 animate-spin" /> : 'Compare'}
          </button>
        </div>

        {cmpResult && (
          <div className="rounded-xl border border-[#E6DFD3] bg-[#FCFBF8] p-5">
            <MarkdownView content={cmpResult.synthesis} />
          </div>
        )}
      </div>
    </div>
  )
}
