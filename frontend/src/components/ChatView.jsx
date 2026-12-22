import React, { useEffect, useRef, useState } from 'react'
import {
  Send,
  AlertCircle,
  FileText,
  ThumbsUp,
  ThumbsDown,
  Bot,
  User,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { api } from '../services/api.js'

const QUICK_PROMPTS = [
  { label: 'English', text: 'When is the last date to pay semester fees?', tone: 'indigo' },
  { label: 'Telugu', text: 'ఫీజు చివరి తేదీ ఎప్పుడు?', tone: 'emerald' },
  { label: 'Tenglish', text: 'fee last date eppudu?', tone: 'emerald' },
  { label: 'Fallback test', text: 'Who won yesterday cricket match?', tone: 'amber' },
]

const TONE_CLASSES = {
  indigo: 'bg-indigo-50 text-indigo-700 border-indigo-200 hover:bg-indigo-100',
  emerald: 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100',
  sky: 'bg-sky-50 text-sky-700 border-sky-200 hover:bg-sky-100',
  amber: 'bg-amber-50 text-amber-800 border-amber-200 hover:bg-amber-100',
  rose: 'bg-rose-50 text-rose-700 border-rose-200 hover:bg-rose-100',
}

function welcomeMessage() {
  return {
    id: 'welcome',
    role: 'bot',
    status: 'welcome',
    text: 'Hi! I am CampusQuery. I answer only from official college documents uploaded by staff — every answer shows its source document and page number. If I can\'t verify something, I\'ll tell you to contact the office.',
    voted: null,
  }
}

export default function ChatView() {
  const [messages, setMessages] = useState([welcomeMessage()])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  async function handleSend(textOverride) {
    const text = (textOverride ?? input).trim()
    if (!text || loading) return

    setError('')
    setMessages((prev) => [...prev, { id: `u-${Date.now()}`, role: 'user', text }])
    if (textOverride === undefined) setInput('')
    setLoading(true)

    try {
      const res = await api.chat(text)
      setMessages((prev) => [
        ...prev,
        {
          id: `b-${Date.now()}`,
          role: 'bot',
          status: res.matched ? 'answered' : 'fallback',
          text: res.answer,
          sources: res.sources || [],
          hits: res.hits || [],
          question: text,
          voted: null,
        },
      ])
    } catch (err) {
      setError(err.message || 'Could not reach the backend on port 8000.')
    } finally {
      setLoading(false)
    }
  }

  async function handleVote(msg, helpful) {
    try {
      await api.feedback({
        question: msg.question,
        helpful,
        chunk_index: msg.hits?.[0]?.chunk_index,
        document: msg.sources?.[0]?.document,
        page: msg.sources?.[0]?.page,
      })
      setMessages((prev) =>
        prev.map((m) => (m.id === msg.id ? { ...m, voted: helpful ? 'up' : 'down' } : m)),
      )
    } catch (err) {
      setError(err.message)
    }
  }

  function clearChat() {
    setMessages([welcomeMessage()])
    setError('')
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      {/* Chat window */}
      <section className="lg:col-span-8 bg-white rounded-2xl border border-slate-200 shadow-sm flex flex-col h-[calc(100vh-11.5rem)] min-h-[540px] overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between bg-slate-50/70">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-full bg-indigo-600 text-white flex items-center justify-center">
              <Bot className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-slate-900 leading-tight">
                CampusQuery Assistant
              </h2>
              <p className="text-xs text-slate-500 flex items-center gap-1.5">
                <span className="inline-block w-1.5 h-1.5 rounded-full bg-emerald-500" />
                Answers grounded in official documents only
              </p>
            </div>
          </div>
          <button
            onClick={clearChat}
            className="text-xs font-medium text-slate-500 hover:text-slate-800 inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg hover:bg-slate-200/60 transition cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Reset
          </button>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-5 space-y-4">
          {messages.map((msg) => {
            if (msg.role === 'user') {
              return (
                <div key={msg.id} className="flex justify-end items-end gap-2 msg-enter">
                  <div className="max-w-[82%] bg-indigo-600 text-white rounded-2xl rounded-br-sm px-4 py-2.5 text-sm shadow-xs leading-relaxed">
                    {msg.text}
                  </div>
                  <div className="w-7 h-7 rounded-full bg-indigo-100 text-indigo-700 flex items-center justify-center shrink-0">
                    <User className="w-3.5 h-3.5" />
                  </div>
                </div>
              )
            }

            const isFallback = msg.status === 'fallback'
            const isWelcome = msg.status === 'welcome'

            return (
              <div key={msg.id} className="flex items-start gap-2.5 msg-enter">
                <div
                  className={`w-7 h-7 rounded-full flex items-center justify-center shrink-0 mt-0.5 ${
                    isFallback ? 'bg-amber-100 text-amber-700' : 'bg-indigo-50 text-indigo-600'
                  }`}
                >
                  {isFallback ? (
                    <AlertCircle className="w-3.5 h-3.5" />
                  ) : (
                    <Bot className="w-3.5 h-3.5" />
                  )}
                </div>

                <div className="max-w-[85%] space-y-1.5">
                  <div
                    className={`rounded-2xl rounded-tl-sm px-4 py-3 text-sm leading-relaxed border ${
                      isFallback
                        ? 'bg-amber-50 border-amber-200 text-amber-950'
                        : 'bg-slate-50 border-slate-200/80 text-slate-800'
                    }`}
                  >
                    {isFallback && (
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-800 mb-1">
                        <AlertCircle className="w-3.5 h-3.5" />
                        Not found in official documents
                      </div>
                    )}
                    <p className={isFallback ? 'font-semibold text-base' : ''}>{msg.text}</p>

                    {/* Source citations — the core differentiator */}
                    {!isWelcome && msg.sources?.length > 0 && (
                      <div className="mt-2.5 pt-2 border-t border-black/5 space-y-1.5">
                        {msg.sources.slice(0, 3).map((s, i) => (
                          <div
                            key={i}
                            className="inline-flex items-center gap-1.5 mr-2 px-2 py-1 rounded-lg bg-white border border-slate-200 text-[11px] text-slate-600"
                          >
                            <FileText className="w-3 h-3 text-indigo-500" />
                            <span className="font-medium">{s.document}</span>
                            <span className="text-slate-400">· page {s.page}</span>
                          </div>
                        ))}
                        {msg.hits?.[0] && (
                          <span className="inline-flex items-center gap-1 px-2 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-medium">
                            Relevance: {Math.round(msg.hits[0].score * 100)}%
                          </span>
                        )}
                      </div>
                    )}
                  </div>

                  {/* Feedback */}
                  {msg.question && msg.status !== 'welcome' && (
                    <div className="flex items-center gap-2 px-1 text-xs text-slate-500">
                      {msg.voted ? (
                        <span className="text-emerald-700 font-medium">
                          {msg.voted === 'up' ? 'Thanks! Marked helpful.' : 'Thanks! Logged for review.'}
                        </span>
                      ) : (
                        <>
                          <span>Was this helpful?</span>
                          <button
                            onClick={() => handleVote(msg, true)}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md border border-slate-200 bg-white hover:bg-emerald-50 hover:border-emerald-300 hover:text-emerald-700 transition cursor-pointer"
                          >
                            <ThumbsUp className="w-3 h-3" /> Yes
                          </button>
                          <button
                            onClick={() => handleVote(msg, false)}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md border border-slate-200 bg-white hover:bg-rose-50 hover:border-rose-300 hover:text-rose-700 transition cursor-pointer"
                          >
                            <ThumbsDown className="w-3 h-3" /> No
                          </button>
                        </>
                      )}
                    </div>
                  )}
                </div>
              </div>
            )
          })}

          {loading && (
            <div className="flex items-center gap-2.5 msg-enter">
              <div className="w-7 h-7 rounded-full bg-indigo-50 text-indigo-600 flex items-center justify-center">
                <Bot className="w-3.5 h-3.5" />
              </div>
              <div className="bg-slate-50 border border-slate-200 rounded-2xl px-4 py-2.5 text-sm text-slate-500 flex items-center gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-indigo-500 animate-bounce" />
                <span className="w-1.5 h-1.5 rounded-full bg-indigo-500 animate-bounce [animation-delay:120ms]" />
                <span className="w-1.5 h-1.5 rounded-full bg-indigo-500 animate-bounce [animation-delay:240ms]" />
                Searching official documents...
              </div>
            </div>
          )}

          {error && (
            <div className="rounded-xl bg-rose-50 border border-rose-200 text-rose-700 px-3.5 py-2.5 text-xs">
              {error}
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {/* Composer */}
        <form
          onSubmit={(e) => {
            e.preventDefault()
            handleSend()
          }}
          className="p-3.5 border-t border-slate-100 bg-white"
        >
          <div className="flex items-center gap-2 bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 focus-within:ring-2 focus-within:ring-indigo-500/30 focus-within:border-indigo-400 transition">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask in English, తెలుగు, or Tenglish..."
              className="flex-1 bg-transparent text-sm py-1.5 outline-none placeholder:text-slate-400"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-300 text-white rounded-lg px-3.5 py-2 text-sm font-medium inline-flex items-center gap-1.5 transition cursor-pointer disabled:cursor-not-allowed"
            >
              <Send className="w-3.5 h-3.5" />
              Ask
            </button>
          </div>
          <p className="mt-2 text-[11px] text-slate-400 flex items-center gap-1.5 px-1">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
            Answers come only from verified college documents — never invented.
          </p>
        </form>
      </section>

      {/* Sidebar */}
      <aside className="lg:col-span-4 space-y-4">
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5">
          <div className="flex items-center gap-2 mb-1">
            <Sparkles className="w-4 h-4 text-indigo-600" />
            <h3 className="text-sm font-semibold text-slate-900">Try Demo Questions</h3>
          </div>
          <p className="text-xs text-slate-500 mb-3.5">
            Test English, Telugu, Tenglish, and the safe fallback.
          </p>
          <div className="flex flex-col gap-2">
            {QUICK_PROMPTS.map((q) => (
              <button
                key={q.label}
                onClick={() => handleSend(q.text)}
                disabled={loading}
                className={`text-left px-3 py-2 rounded-xl border transition cursor-pointer disabled:opacity-60 ${TONE_CLASSES[q.tone]}`}
              >
                <div className="text-[11px] font-semibold uppercase tracking-wide opacity-80">
                  {q.label}
                </div>
                <div className="text-xs font-medium mt-0.5 truncate">{q.text}</div>
              </button>
            ))}
          </div>
        </div>

        <div className="bg-gradient-to-br from-slate-900 to-indigo-950 text-white rounded-2xl p-5 shadow-sm">
          <h3 className="text-sm font-semibold mb-3">How CampusQuery Works</h3>
          <ul className="space-y-2.5 text-xs text-slate-200">
            <li className="flex gap-2">
              <span className="text-emerald-400 font-bold">01</span>
              <span>Staff upload official PDF circulars in the Admin tab.</span>
            </li>
            <li className="flex gap-2">
              <span className="text-emerald-400 font-bold">02</span>
              <span>AI extracts text, chunks it, and builds a vector index.</span>
            </li>
            <li className="flex gap-2">
              <span className="text-emerald-400 font-bold">03</span>
              <span>Every answer shows the exact document &amp; page it came from.</span>
            </li>
            <li className="flex gap-2">
              <span className="text-emerald-400 font-bold">04</span>
              <span>No verified match → safe "contact the office" fallback.</span>
            </li>
          </ul>
        </div>
      </aside>
    </div>
  )
}
