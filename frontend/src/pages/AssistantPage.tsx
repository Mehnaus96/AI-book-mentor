import { useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  BookOpen,
  ChevronDown,
  ChevronUp,
  Loader2,
  Plus,
  Send,
  Trash2,
} from 'lucide-react'
import { apiRequest, getToken } from '../lib/api'
import { MarkdownView } from '../components/MarkdownView'

export function AssistantPage() {
  const [books, setBooks] = useState<any[]>([])
  const [conversations, setConversations] = useState<any[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const [messages, setMessages] = useState<any[]>([])
  const [scopeMode, setScopeMode] = useState<'library' | 'single' | 'multi'>('library')
  const [selectedBookIds, setSelectedBookIds] = useState<number[]>([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const [expandedCiteMsg, setExpandedCiteMsg] = useState<number | null>(null)
  const [suggestedPrompts, setSuggestedPrompts] = useState<string[]>([])
  const [llmProvider, setLlmProvider] = useState<string>('extractive')
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    Promise.all([
      apiRequest<any[]>('/books'),
      apiRequest<any[]>('/conversations'),
      apiRequest<any>('/preferences').catch(() => null),
    ])
      .then(async ([bList, cList, prefs]) => {
        const ready = bList.filter((b) => b.processing_status === 'completed')
        setBooks(ready)
        setConversations(cList)
        if (prefs?.llm_provider) setLlmProvider(prefs.llm_provider)
        if (cList.length > 0) loadConversation(cList[0].id)

        // Build book-aware starter prompts from the user's real first book instead of hardcoded unrelated topics
        if (ready.length > 0) {
          try {
            const detail = await apiRequest(`/books/${ready[0].id}`)
            const realChapters = (detail.chapters || []).filter(
              (ch: any) => !/^(contents|copyright|title page|dedication|also by|index|acknowledg|about the author|bibliography)/i.test(ch.title) && ch.word_count > 100
            )
            const prompts: string[] = []
            if (realChapters.length > 0) {
              prompts.push(`What is the main argument of ${realChapters[0].title}?`)
            }
            if (realChapters.length > 1) {
              prompts.push(`Explain ${realChapters[1].title} from ${ready[0].title}`)
            }
            const topConcept = (detail.concepts || []).find((c: any) => c.concept_name.length >= 5)
            if (topConcept) {
              prompts.push(`What does ${ready[0].title} say about ${topConcept.concept_name.toLowerCase()}?`)
            }
            setSuggestedPrompts(prompts)
          } catch {
            setSuggestedPrompts([])
          }
        }
      })
      .catch((e) => setError(e.message))
  }, [])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  const loadConversation = async (id: number) => {
    try {
      const c = await apiRequest(`/conversations/${id}`)
      setActiveId(c.id)
      setMessages(c.messages || [])
      setScopeMode(c.scope_mode || 'library')
      setSelectedBookIds(c.selected_book_ids || [])
    } catch (e: any) {
      setError(e.message)
    }
  }

  const startNewConvo = async () => {
    try {
      const c = await apiRequest('/conversations', {
        method: 'POST',
        body: JSON.stringify({ title: 'New Conversation', scope_mode: scopeMode, selected_book_ids: selectedBookIds }),
      })
      setConversations((prev) => [c, ...prev])
      setActiveId(c.id)
      setMessages([])
      setError('')
    } catch (e: any) {
      setError(e.message)
    }
  }

  const clearConvo = async () => {
    if (!activeId) return
    await apiRequest(`/conversations/${activeId}/messages`, { method: 'DELETE' })
    setMessages([])
  }

  const toggleBook = (id: number) => {
    if (scopeMode === 'single') {
      setSelectedBookIds([id])
    } else {
      setSelectedBookIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]))
    }
  }

  const sendMessage = async (promptOverride?: string) => {
    const text = (promptOverride ?? input).trim()
    if (!text || sending) return
    setError('')
    setInput('')
    setSending(true)

    let targetId = activeId
    try {
      if (!targetId) {
        const c = await apiRequest('/conversations', {
          method: 'POST',
          body: JSON.stringify({ title: text.slice(0, 60), scope_mode: scopeMode, selected_book_ids: selectedBookIds }),
        })
        targetId = c.id
        setActiveId(c.id)
        setConversations((prev) => [c, ...prev])
      }

      const tempUser = { id: Date.now(), role: 'user', content: text, citations: [] }
      const tempAsstId = Date.now() + 1
      setMessages((prev) => [...prev, tempUser, { id: tempAsstId, role: 'assistant', content: '', citations: [], streaming: true }])

      const token = getToken()
      const res = await fetch(`/api/v1/conversations/${targetId}/stream`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ content: text, scope_mode: scopeMode, selected_book_ids: selectedBookIds }),
      })

      if (!res.ok || !res.body) {
        const errText = await res.text()
        throw new Error(errText || 'Failed to stream response')
      }

      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const events = buffer.split('\n\n')
        buffer = events.pop() || ''

        for (const ev of events) {
          const line = ev.split('\n').find((l) => l.startsWith('data:'))
          if (!line) continue
          const data = JSON.parse(line.slice(5).trim())
          if (data.type === 'meta') {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAsstId
                  ? {
                      ...m,
                      citations: data.citations || [],
                      retrieved_chunks: data.retrieved_chunks || [],
                      relevance_note: data.relevance_note,
                      provider_used: data.provider_used,
                      model_used: data.model_used,
                      is_extractive_mode: data.is_extractive_mode,
                    }
                  : m
              )
            )
          } else if (data.type === 'delta') {
            setMessages((prev) =>
              prev.map((m) => (m.id === tempAsstId ? { ...m, content: (m.content || '') + data.text } : m))
            )
          } else if (data.type === 'done') {
            setMessages((prev) => prev.map((m) => (m.id === tempAsstId ? data.message : m)))
          } else if (data.type === 'error') {
            setError(`${data.code}: ${data.message}`)
            setMessages((prev) =>
              prev.map((m) => (m.id === tempAsstId ? { ...m, content: `**AI Error (${data.code}):** ${data.message}`, error_code: data.code } : m))
            )
          }
        }
      }

      const updatedConvos = await apiRequest<any[]>('/conversations')
      setConversations(updatedConvos)
    } catch (e: any) {
      setError(e.message)
      setMessages((prev) => prev.filter((m) => !m.streaming))
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="h-[calc(100vh-5rem)] flex flex-col lg:flex-row gap-5">
      {/* Left Conversation History */}
      <div className="lg:w-64 shrink-0 bm-card flex flex-col overflow-hidden max-h-48 lg:max-h-none">
        <div className="p-3.5 border-b border-[#E6DFD3] flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider text-[#5A6478]">Threads</span>
          <button onClick={startNewConvo} className="bm-btn-primary px-2.5 py-1 text-xs flex items-center gap-1">
            <Plus className="h-3.5 w-3.5" /> New
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {conversations.length === 0 ? (
            <p className="text-xs text-[#7A8294] p-3">No threads yet. Ask a question to begin.</p>
          ) : (
            conversations.map((c) => (
              <button
                key={c.id}
                onClick={() => loadConversation(c.id)}
                className={`w-full text-left px-3 py-2 rounded-lg text-xs transition ${
                  activeId === c.id ? 'bg-[#FDF3E4] text-[#172033] border border-[#EED4AD] font-medium' : 'hover:bg-[#F3EFE7] text-[#4A5568]'
                }`}
              >
                <div className="truncate">{c.title}</div>
                <div className="text-[10.5px] text-[#858D9D] mt-0.5">{c.scope_mode} · {c.message_count ?? 0} msgs</div>
              </button>
            ))
          )}
        </div>
      </div>

      {/* Main RAG Chat Workspace */}
      <div className="flex-1 min-w-0 bm-card flex flex-col overflow-hidden">
        {/* Scope Header */}
        <div className="px-5 py-3.5 border-b border-[#E6DFD3] bg-[#FCFBF8] space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h1 className="font-editorial text-xl text-[#172033]">AI Book Assistant</h1>
              <p className="text-[11.5px] text-[#6B7487]">Grounded RAG chat with real passage retrieval & citation verification</p>
            </div>
            <div className="flex items-center gap-2">
              {(['library', 'single', 'multi'] as const).map((m) => (
                <button
                  key={m}
                  onClick={() => { setScopeMode(m); if (m === 'library') setSelectedBookIds([]) }}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize transition ${
                    scopeMode === m ? 'bg-[#172033] text-white' : 'bg-[#F3EFE7] text-[#4A5568] hover:bg-[#EAE3D5]'
                  }`}
                >
                  {m === 'library' ? 'Entire Library' : m === 'single' ? 'Single Book' : 'Multi-Book'}
                </button>
              ))}
              {activeId && (
                <button onClick={clearConvo} title="Clear conversation" className="p-1.5 rounded-lg text-[#7A8294] hover:text-red-600 hover:bg-red-50">
                  <Trash2 className="h-4 w-4" />
                </button>
              )}
            </div>
          </div>

          {scopeMode !== 'library' && (
            <div className="flex flex-wrap gap-1.5">
              {books.length === 0 ? (
                <span className="text-xs text-[#8A92A2]">Upload books in My Library first.</span>
              ) : (
                books.map((b) => {
                  const sel = selectedBookIds.includes(b.id)
                  return (
                    <button
                      key={b.id}
                      onClick={() => toggleBook(b.id)}
                      className={`px-2.5 py-1 rounded-full text-xs border transition flex items-center gap-1 ${
                        sel ? 'bg-[#FDF3E4] border-[#B46B1B] text-[#7E4912] font-medium' : 'bg-white border-[#E6DFD3] text-[#4A5568]'
                      }`}
                    >
                      <BookOpen className="h-3 w-3" /> {b.title}
                    </button>
                  )
                })
              )}
            </div>
          )}
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-5 py-5 space-y-5">
          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700 flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" /> {error}
            </div>
          )}

          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center py-10">
              <BookOpen className="h-9 w-9 text-[#B46B1B] mb-3 opacity-80" />
              <h2 className="font-editorial text-2xl text-[#172033] mb-1">Interrogate your library</h2>
              <p className="text-sm text-[#6B7487] max-w-md mb-4">
                Ask questions, request comparisons, or probe specific concepts. Every answer prioritizes your selected books and shows exact retrieved excerpts.
              </p>
              {llmProvider === 'extractive' && (
                <div className="mb-5 max-w-lg rounded-xl bg-[#FDF8F0] border border-[#EED4AD] px-4 py-2.5 text-xs text-[#6E4514]">
                  <strong>Local Extractive Mode active:</strong> Answers quote matching sentences verbatim from your books without an LLM. For ChatGPT-style synthesis and paraphrasing, connect <strong>Ollama</strong> or an <strong>OpenAI-compatible API</strong> in <a href="/settings" className="underline font-semibold">Settings</a>.
                </div>
              )}
              {suggestedPrompts.length > 0 && (
                <div className="flex flex-wrap justify-center gap-2 max-w-2xl">
                  {suggestedPrompts.map((q) => (
                    <button
                      key={q}
                      onClick={() => sendMessage(q)}
                      className="px-3.5 py-2 rounded-full text-xs bg-[#F3EFE7] border border-[#E6DFD3] text-[#172033] hover:border-[#B46B1B] transition"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ) : (
            messages.map((m) => (
              <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div
                  className={`max-w-[88%] lg:max-w-[78%] rounded-2xl px-4.5 py-3.5 ${
                    m.role === 'user'
                      ? 'bg-[#172033] text-[#FAF8F4]'
                      : 'bg-[#FAF8F4] border border-[#E6DFD3] text-[#172033]'
                  }`}
                >
                  {m.role === 'user' ? (
                    <p className="text-[14px] leading-relaxed">{m.content}</p>
                  ) : (
                    <>
                      {m.content ? (
                        <MarkdownView content={m.content} />
                      ) : (
                        <div className="flex items-center gap-2 text-xs text-[#6B7487]">
                          <Loader2 className="h-3.5 w-3.5 animate-spin text-[#B46B1B]" /> Retrieving passages & synthesizing...
                        </div>
                      )}

                      {m.relevance_note && (
                        <div className="mt-3 pt-2.5 border-t border-[#E8E2D6] flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#6B7487]">
                          <span>{m.relevance_note}</span>
                          <span className="font-mono bg-white border border-[#E6DFD3] px-1.5 py-0.5 rounded">
                            {m.provider_used}{m.is_extractive_mode ? ' · extractive' : ''}
                          </span>
                        </div>
                      )}

                      {m.citations?.length > 0 && (
                        <div className="mt-2.5">
                          <button
                            onClick={() => setExpandedCiteMsg(expandedCiteMsg === m.id ? null : m.id)}
                            className="text-xs font-medium text-[#B46B1B] flex items-center gap-1 hover:underline"
                          >
                            {expandedCiteMsg === m.id ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                            View {m.citations.length} retrieved source passage(s)
                          </button>
                          {expandedCiteMsg === m.id && (
                            <div className="mt-2 space-y-2">
                              {m.citations.map((c: any) => (
                                <div key={c.ref} className="rounded-lg bg-white border border-[#E6DFD3] p-3 text-xs">
                                  <div className="flex justify-between gap-2 font-medium text-[#172033] mb-1">
                                    <span>[{c.ref}] {c.book_title} {c.location ? `· ${c.location}` : ''}</span>
                                    <span className="font-mono text-[#965713]">sim {Number(c.score).toFixed(2)}</span>
                                  </div>
                                  <p className="text-[#4A5568] leading-relaxed">{c.excerpt}</p>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            ))
          )}
          <div ref={endRef} />
        </div>

        {/* Composer */}
        <div className="p-4 border-t border-[#E6DFD3] bg-[#FCFBF8]">
          <form
            onSubmit={(e) => { e.preventDefault(); sendMessage() }}
            className="flex gap-2.5"
          >
            <input
              className="bm-input flex-1"
              placeholder={books.length === 0 ? 'Upload a book in My Library to start asking...' : 'Ask a question grounded in your selected books...'}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={sending}
            />
            <button type="submit" disabled={sending || !input.trim()} className="bm-btn-amber px-4 py-2 text-sm flex items-center gap-2 shrink-0">
              {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
              Send
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
