import React, { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  Loader2,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { apiRequest } from '../lib/api'

const CATEGORIES = [
  'All',
  'Psychology & Habits',
  'Productivity',
  'Cybersecurity',
  'Computer Science & AI',
  'Learning & Cognition',
  'Philosophy',
  'Strategy & Business',
  'General',
]

export function LibraryPage() {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const [books, setBooks] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('All')
  const [sortBy, setSortBy] = useState('recent')
  const [showUpload, setShowUpload] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [importingStarter, setImportingStarter] = useState(false)
  const [error, setError] = useState('')
  const [selectedBook, setSelectedBook] = useState<any>(null)
  const [reprocessing, setReprocessing] = useState(false)

  // Upload form
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [author, setAuthor] = useState('')
  const [upCat, setUpCat] = useState('General')
  const [description, setDescription] = useState('')

  const loadBooks = async () => {
    setLoading(true)
    try {
      const qs = new URLSearchParams()
      if (search.trim()) qs.set('search', search.trim())
      if (category !== 'All') qs.set('category', category)
      qs.set('sort_by', sortBy)
      const list = await apiRequest<any[]>(`/books?${qs.toString()}`)
      setBooks(list)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadBooks()
  }, [category, sortBy])

  useEffect(() => {
    const bid = searchParams.get('book')
    if (bid) {
      openBookDetail(Number(bid))
    }
  }, [searchParams])

  const openBookDetail = async (id: number) => {
    try {
      const detail = await apiRequest(`/books/${id}`)
      setSelectedBook(detail)
    } catch (e: any) {
      setError(e.message)
    }
  }

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!file) return
    setUploading(true)
    setError('')
    try {
      const form = new FormData()
      form.append('file', file)
      if (title.trim()) form.append('title', title.trim())
      if (author.trim()) form.append('author', author.trim())
      form.append('category', upCat)
      if (description.trim()) form.append('description', description.trim())
      const detail = await apiRequest('/books/upload', { method: 'POST', body: form })
      setShowUpload(false)
      setFile(null); setTitle(''); setAuthor(''); setDescription('')
      await loadBooks()
      setSelectedBook(detail)
    } catch (e: any) {
      setError(e.message)
    } finally {
      setUploading(false)
    }
  }

  const handleImportStarter = async () => {
    setImportingStarter(true)
    setError('')
    try {
      await apiRequest('/books/import-starter', { method: 'POST' })
      await loadBooks()
    } catch (e: any) {
      setError(e.message)
    } finally {
      setImportingStarter(false)
    }
  }

  const handleReprocess = async (id: number) => {
    setReprocessing(true)
    try {
      const detail = await apiRequest(`/books/${id}/reprocess`, { method: 'POST' })
      setSelectedBook(detail)
      await loadBooks()
    } catch (e: any) {
      setError(e.message)
    } finally {
      setReprocessing(false)
    }
  }

  const handleDelete = async (id: number) => {
    if (!confirm('Delete this book and all indexed chunks/vectors?')) return
    try {
      await apiRequest(`/books/${id}`, { method: 'DELETE' })
      setSelectedBook(null)
      setSearchParams({})
      await loadBooks()
    } catch (e: any) {
      setError(e.message)
    }
  }

  const updateProgress = async (id: number, pct: number) => {
    try {
      const detail = await apiRequest(`/books/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({ reading_progress_pct: pct, is_read: pct >= 100 }),
      })
      setSelectedBook(detail)
      setBooks((prev) => prev.map((b) => (b.id === id ? { ...b, reading_progress_pct: pct, is_read: pct >= 100 } : b)))
    } catch (e: any) {
      setError(e.message)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.16em] text-[#B46B1B] font-semibold mb-1">Digital Collection</p>
          <h1 className="font-editorial text-3xl font-medium text-[#172033]">My Library</h1>
          <p className="text-sm text-[#5A6478] mt-1">Upload PDF, EPUB, TXT, or Markdown books. Text is cleaned, chunked, and vector-indexed automatically.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={handleImportStarter}
            disabled={importingStarter}
            className="bm-btn-secondary px-3.5 py-2 text-sm flex items-center gap-1.5"
          >
            {importingStarter ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4 text-[#B46B1B]" />}
            Import Starter Guides
          </button>
          <button onClick={() => setShowUpload(true)} className="bm-btn-primary px-4 py-2 text-sm flex items-center gap-2">
            <Upload className="h-4 w-4" /> Upload Book
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 flex items-center justify-between">
          <span>{error}</span>
          <button onClick={() => setError('')}><X className="h-4 w-4" /></button>
        </div>
      )}

      {/* Search & Filters */}
      <div className="bm-card p-4 flex flex-col md:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="h-4 w-4 text-[#8A92A2] absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            className="bm-input pl-9"
            placeholder="Search by title, author, or description..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && loadBooks()}
          />
        </div>
        <select className="bm-input md:w-48" value={category} onChange={(e) => setCategory(e.target.value)}>
          {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <select className="bm-input md:w-44" value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
          <option value="recent">Sort: Recent</option>
          <option value="title">Sort: Title (A-Z)</option>
          <option value="author">Sort: Author</option>
          <option value="progress">Sort: Progress</option>
          <option value="words">Sort: Length</option>
        </select>
        <button onClick={loadBooks} className="bm-btn-secondary px-4 py-2 text-sm">Apply</button>
      </div>

      {/* Book Grid */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {[1, 2, 3].map((i) => <div key={i} className="h-48 bm-card animate-pulse bg-[#F1ECE2]" />)}
        </div>
      ) : books.length === 0 ? (
        <div className="bm-card p-12 text-center">
          <BookOpen className="h-10 w-10 text-[#B46B1B] mx-auto mb-3 opacity-80" />
          <h3 className="font-editorial text-2xl text-[#172033] mb-1.5">Your bookshelf is empty</h3>
          <p className="text-sm text-[#6B7487] max-w-md mx-auto mb-6">
            Upload a real PDF, EPUB, TXT, or Markdown book — or import 3 real Markdown study guides (Habits, Deep Focus, RAG Security) through the full ingestion pipeline.
          </p>
          <div className="flex justify-center gap-3 flex-wrap">
            <button onClick={() => setShowUpload(true)} className="bm-btn-primary px-5 py-2.5 text-sm">Upload First Book</button>
            <button onClick={handleImportStarter} disabled={importingStarter} className="bm-btn-secondary px-5 py-2.5 text-sm">
              {importingStarter ? 'Importing & Indexing...' : 'Import 3 Starter Study Guides'}
            </button>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {books.map((b) => (
            <div
              key={b.id}
              onClick={() => openBookDetail(b.id)}
              className="bm-card p-5 hover:border-[#CFC1A9] transition cursor-pointer flex flex-col justify-between"
            >
              <div className="flex gap-4">
                <div
                  className="w-16 h-24 rounded-lg shrink-0 flex flex-col justify-between p-2 text-white shadow-sm"
                  style={{ backgroundColor: b.cover_color || '#1E293B' }}
                >
                  <span className="text-[9px] font-mono uppercase opacity-75">{b.file_format}</span>
                  <BookOpen className="h-5 w-5 opacity-70" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-[10.5px] uppercase tracking-wider font-medium text-[#965713] mb-1 truncate">{b.category}</div>
                  <h3 className="font-editorial text-[19px] leading-snug text-[#172033] line-clamp-2">{b.title}</h3>
                  <p className="text-xs text-[#6B7487] truncate mt-0.5">{b.author}</p>
                  <div className="mt-2.5 flex items-center gap-1.5 text-[11px]">
                    {b.processing_status === 'completed' ? (
                      <span className="inline-flex items-center gap-1 text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full">
                        <CheckCircle2 className="h-3 w-3" /> Indexed
                      </span>
                    ) : b.processing_status === 'failed' ? (
                      <span className="inline-flex items-center gap-1 text-red-700 bg-red-50 border border-red-200 px-2 py-0.5 rounded-full">
                        <AlertCircle className="h-3 w-3" /> Failed
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-amber-700 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded-full">
                        <Loader2 className="h-3 w-3 animate-spin" /> {b.processing_status}
                      </span>
                    )}
                  </div>
                </div>
              </div>

              <div className="mt-4 pt-3.5 border-t border-[#EFEAE0]">
                <div className="flex justify-between text-[11.5px] text-[#6B7487] mb-1.5">
                  <span>{b.chapter_count} ch. · {b.chunk_count} chunks · {b.word_count.toLocaleString()} words</span>
                  <span>{b.reading_progress_pct}%</span>
                </div>
                <div className="h-1.5 rounded-full bg-[#ECE6DA] overflow-hidden">
                  <div className="h-full bg-[#B46B1B] rounded-full" style={{ width: `${Math.min(100, b.reading_progress_pct)}%` }} />
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Upload Modal */}
      {showUpload && (
        <div className="fixed inset-0 z-50 bg-[#172033]/40 flex items-center justify-center p-4">
          <div className="bm-card w-full max-w-lg p-6 lg:p-7 relative">
            <button onClick={() => setShowUpload(false)} className="absolute right-4 top-4 text-[#7A8294] hover:text-[#172033]">
              <X className="h-5 w-5" />
            </button>
            <h2 className="font-editorial text-2xl text-[#172033] mb-1">Upload & Index Book</h2>
            <p className="text-xs text-[#6B7487] mb-5">Max 30 MB · Formats: PDF, EPUB, TXT, Markdown</p>

            <form onSubmit={handleUpload} className="space-y-3.5">
              <div className="rounded-xl border border-dashed border-[#CFC4B0] bg-[#FAF8F4] p-4 text-center">
                <input
                  type="file"
                  accept=".pdf,.epub,.txt,.md"
                  required
                  onChange={(e) => {
                    const f = e.target.files?.[0] || null
                    setFile(f)
                    if (f && !title) setTitle(f.name.replace(/\.[^.]+$/, '').replace(/[_-]/g, ' '))
                  }}
                  className="text-sm w-full"
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-medium text-[#3D475B] mb-1 block">Title</label>
                  <input className="bm-input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Auto-detected if blank" />
                </div>
                <div>
                  <label className="text-xs font-medium text-[#3D475B] mb-1 block">Author</label>
                  <input className="bm-input" value={author} onChange={(e) => setAuthor(e.target.value)} placeholder="Author name" />
                </div>
              </div>
              <div>
                <label className="text-xs font-medium text-[#3D475B] mb-1 block">Category</label>
                <select className="bm-input" value={upCat} onChange={(e) => setUpCat(e.target.value)}>
                  {CATEGORIES.filter((c) => c !== 'All').map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              </div>
              <div>
                <label className="text-xs font-medium text-[#3D475B] mb-1 block">Description (optional)</label>
                <textarea className="bm-input" rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setShowUpload(false)} className="bm-btn-secondary px-4 py-2 text-sm">Cancel</button>
                <button type="submit" disabled={uploading || !file} className="bm-btn-amber px-5 py-2 text-sm flex items-center gap-2">
                  {uploading ? <><Loader2 className="h-4 w-4 animate-spin" /> Processing...</> : 'Upload & Process'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Book Detail Slide-over */}
      {selectedBook && (
        <div className="fixed inset-0 z-50 bg-[#172033]/35 flex justify-end">
          <div className="bg-[#FAF8F4] w-full max-w-xl h-full overflow-y-auto border-l border-[#E6DFD3] p-6 lg:p-7 shadow-xl space-y-6">
            <div className="flex items-start justify-between gap-4">
              <div>
                <div className="text-xs uppercase tracking-wider font-semibold text-[#B46B1B] mb-1">{selectedBook.category}</div>
                <h2 className="font-editorial text-2xl text-[#172033]">{selectedBook.title}</h2>
                <p className="text-sm text-[#5A6478]">{selectedBook.author}</p>
              </div>
              <button onClick={() => { setSelectedBook(null); setSearchParams({}) }} className="p-1.5 rounded-lg hover:bg-[#ECE6DA]">
                <X className="h-5 w-5 text-[#5A6478]" />
              </button>
            </div>

            {selectedBook.processing_error && (
              <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                <strong>Processing Error:</strong> {selectedBook.processing_error}
              </div>
            )}

            <div className="grid grid-cols-3 gap-3">
              {[
                { k: 'Words', v: selectedBook.word_count.toLocaleString() },
                { k: 'Chapters', v: selectedBook.chapter_count },
                { k: 'Pages', v: selectedBook.page_count ?? 'Reflowable' },
              ].map((s) => (
                <div key={s.k} className="bm-card px-3.5 py-3 text-center">
                  <div className="text-[11px] text-[#7A8294]">{s.k}</div>
                  <div className="font-editorial text-xl text-[#172033]">{s.v}</div>
                </div>
              ))}
            </div>

            {selectedBook.description && <p className="text-sm text-[#3D475B] leading-relaxed">{selectedBook.description}</p>}

            <div className="bm-card p-4 space-y-2.5">
              <div className="flex justify-between text-xs font-medium text-[#172033]">
                <span>Reading Progress</span>
                <span>{selectedBook.reading_progress_pct}%</span>
              </div>
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={selectedBook.reading_progress_pct}
                onChange={(e) => updateProgress(selectedBook.id, Number(e.target.value))}
                className="w-full accent-[#B46B1B]"
              />
              <div className="text-[11px] font-mono text-[#7A8294]">
                Index: {selectedBook.embedding_provider || 'pending'} · {selectedBook.chunk_count} chunks
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              <button onClick={() => navigate('/assistant')} className="bm-btn-primary px-4 py-2 text-xs">Ask in AI Assistant</button>
              <button onClick={() => navigate('/teach')} className="bm-btn-amber px-4 py-2 text-xs">Teach Me From Book</button>
              <button onClick={() => handleReprocess(selectedBook.id)} disabled={reprocessing} className="bm-btn-secondary px-3 py-2 text-xs flex items-center gap-1.5">
                <RefreshCw className={`h-3.5 w-3.5 ${reprocessing ? 'animate-spin' : ''}`} /> Reprocess
              </button>
              <button onClick={() => handleDelete(selectedBook.id)} className="bm-btn-secondary px-3 py-2 text-xs text-red-700 border-red-200 hover:bg-red-50 flex items-center gap-1.5">
                <Trash2 className="h-3.5 w-3.5" /> Delete
              </button>
            </div>

            {/* Extracted Concepts */}
            {selectedBook.concepts?.length > 0 && (
              <div>
                <h3 className="text-xs uppercase tracking-wider font-semibold text-[#5A6478] mb-2">Extracted Concepts</h3>
                <div className="flex flex-wrap gap-1.5">
                  {selectedBook.concepts.map((c: any) => (
                    <span key={c.id} className="px-2.5 py-1 rounded-full text-xs bg-white border border-[#E6DFD3] text-[#172033]">
                      {c.concept_name} <span className="text-[#8A92A2]">({c.frequency})</span>
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Chapters */}
            {selectedBook.chapters?.length > 0 && (
              <div>
                <h3 className="text-xs uppercase tracking-wider font-semibold text-[#5A6478] mb-2">Extracted Sections / Chapters</h3>
                <div className="space-y-2">
                  {selectedBook.chapters.map((ch: any) => (
                    <div key={ch.id} className="bm-card p-3.5">
                      <div className="flex justify-between gap-2 text-sm font-medium text-[#172033]">
                        <span>{ch.chapter_number}. {ch.title}</span>
                        {ch.start_page && (
                          <span className="text-[11px] font-mono text-[#965713] shrink-0">
                            p. {ch.start_page}{ch.end_page && ch.end_page !== ch.start_page ? `–${ch.end_page}` : ''}
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-[#6B7487] mt-1 line-clamp-2">{ch.content_preview}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
