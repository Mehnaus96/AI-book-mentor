import React, { useState } from 'react'
import { BookOpen, ShieldCheck, Sparkles, ArrowRight } from 'lucide-react'
import { useAuth } from '../context/AuthContext'

export function AuthPage() {
  const { login, register } = useAuth()
  const [mode, setMode] = useState<'login' | 'register'>('register')
  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      if (mode === 'login') {
        await login(email, password)
      } else {
        await register(email, fullName, password)
      }
    } catch (err: any) {
      setError(err.message || 'Authentication failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen bg-[#FAF8F4] flex flex-col lg:flex-row">
      {/* Editorial left column */}
      <div className="lg:w-[52%] bg-[#172033] text-[#FAF8F4] px-10 py-14 lg:px-16 flex flex-col justify-between">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-[#B46B1B] flex items-center justify-center">
            <BookOpen className="h-5 w-5 text-white" />
          </div>
          <div>
            <div className="font-editorial text-xl tracking-tight">BookMentor AI</div>
            <div className="text-[11px] uppercase tracking-[0.16em] text-[#C8BEB0]">Knowledge Platform</div>
          </div>
        </div>

        <div className="max-w-lg my-14 lg:my-0">
          <p className="text-[#D4954F] text-xs uppercase tracking-[0.18em] font-medium mb-4">
            Intelligent Reading Companion
          </p>
          <h1 className="font-editorial text-4xl lg:text-[44px] leading-[1.15] font-normal text-[#FAF8F4] mb-6">
            Read less passively.<br />Understand more deeply.
          </h1>
          <p className="text-[#C7CEDA] text-[15px] leading-relaxed mb-10">
            Transform your digital library into a searchable, citable knowledge system. Upload PDFs, EPUBs, TXT, or Markdown books, ask grounded questions across authors, learn in five guided stages, and experiment safely inside an isolated AI Security Lab.
          </p>

          <div className="space-y-4 border-t border-[#2A354E] pt-7">
            <div className="flex items-start gap-3">
              <Sparkles className="h-4 w-4 text-[#D4954F] mt-1 shrink-0" />
              <p className="text-sm text-[#D6DCE6]">
                <span className="text-white font-medium">Honest RAG Attribution.</span> Every answer cites real retrieved chapters and pages—never invented references.
              </p>
            </div>
            <div className="flex items-start gap-3">
              <ShieldCheck className="h-4 w-4 text-[#D4954F] mt-1 shrink-0" />
              <p className="text-sm text-[#D6DCE6]">
                <span className="text-white font-medium">Privacy & Local First.</span> Works with local embeddings, optional Ollama models, and explicit external API consent.
              </p>
            </div>
          </div>
        </div>

        <p className="text-xs text-[#8C96AA]">
          Built for deep readers, researchers, and AI security experimentation.
        </p>
      </div>

      {/* Right authentication panel */}
      <div className="lg:w-[48%] flex items-center justify-center p-8 lg:p-16">
        <div className="w-full max-w-md bm-card p-8 lg:p-10">
          <div className="flex gap-2 p-1 rounded-lg bg-[#F3EFE7] border border-[#E6DFD3] mb-7">
            <button
              type="button"
              onClick={() => { setMode('register'); setError('') }}
              className={`flex-1 py-2 text-sm font-medium rounded-md transition ${
                mode === 'register' ? 'bg-white text-[#172033] shadow-sm' : 'text-[#5A6478] hover:text-[#172033]'
              }`}
            >
              Create account
            </button>
            <button
              type="button"
              onClick={() => { setMode('login'); setError('') }}
              className={`flex-1 py-2 text-sm font-medium rounded-md transition ${
                mode === 'login' ? 'bg-white text-[#172033] shadow-sm' : 'text-[#5A6478] hover:text-[#172033]'
              }`}
            >
              Sign in
            </button>
          </div>

          <h2 className="font-editorial text-2xl text-[#172033] mb-1">
            {mode === 'register' ? 'Start your private library' : 'Welcome back'}
          </h2>
          <p className="text-sm text-[#5A6478] mb-6">
            {mode === 'register'
              ? 'Each account has isolated document storage and vector retrieval.'
              : 'Sign in to continue your reading sessions and insights.'}
          </p>

          {error && (
            <div className="mb-5 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <div>
                <label className="block text-xs font-medium text-[#3D475B] mb-1.5">Full name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alex Mercer"
                  className="bm-input"
                />
              </div>
            )}
            <div>
              <label className="block text-xs font-medium text-[#3D475B] mb-1.5">Email address</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="alex@example.com"
                className="bm-input"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[#3D475B] mb-1.5">Password</label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 8 characters"
                className="bm-input"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full bm-btn-primary py-2.5 px-4 text-sm flex items-center justify-center gap-2 mt-2"
            >
              <span>{submitting ? 'Please wait...' : mode === 'register' ? 'Create Library Account' : 'Sign in'}</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
