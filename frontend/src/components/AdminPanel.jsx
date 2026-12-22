import React, { useCallback, useEffect, useState } from 'react'
import {
  Lock,
  Upload,
  FileText,
  Trash2,
  LogOut,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Inbox,
} from 'lucide-react'
import { api } from '../services/api.js'

export default function AdminPanel() {
  const [token, setToken] = useState(() => sessionStorage.getItem('admin_token') || '')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [authError, setAuthError] = useState('')

  const [documents, setDocuments] = useState([])
  const [unanswered, setUnanswered] = useState([])
  const [notice, setNotice] = useState(null)
  const [busy, setBusy] = useState(false)

  const showNotice = (type, text) => {
    setNotice({ type, text })
    setTimeout(() => setNotice(null), 4500)
  }

  const loadData = useCallback(async () => {
    if (!token) return
    try {
      const [docs, unans] = await Promise.all([
        api.listDocuments(token),
        api.unanswered(token).catch(() => ({ items: [] })),
      ])
      setDocuments(Array.isArray(docs) ? docs : docs.documents || [])
      setUnanswered(unans.items || unans.questions || unans || [])
    } catch (err) {
      if (err.message.toLowerCase().includes('401') || err.message.toLowerCase().includes('auth')) {
        sessionStorage.removeItem('admin_token')
        setToken('')
      }
      showNotice('err', err.message)
    }
  }, [token])

  useEffect(() => {
    loadData()
  }, [loadData])

  async function handleLogin(e) {
    e.preventDefault()
    setAuthError('')
    try {
      const res = await api.adminLogin(username.trim(), password)
      const t = res.token || res.access_token
      sessionStorage.setItem('admin_token', t)
      setToken(t)
      setPassword('')
    } catch (err) {
      setAuthError(err.message)
    }
  }

  function handleLogout() {
    sessionStorage.removeItem('admin_token')
    setToken('')
    setDocuments([])
    setUnanswered([])
  }

  async function handleUpload(e) {
    const file = e.target.files?.[0]
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      showNotice('err', 'Only PDF files are supported.')
      e.target.value = ''
      return
    }
    setBusy(true)
    try {
      const res = await api.uploadDocument(token, file)
      showNotice(
        'ok',
        `Indexed "${res.filename || file.name}" — ${res.chunks_added ?? res.chunks ?? '?'} chunks added!`,
      )
      await loadData()
    } catch (err) {
      showNotice('err', err.message)
    } finally {
      setBusy(false)
      e.target.value = ''
    }
  }

  async function handleDeactivate(doc) {
    if (!window.confirm(`Deactivate "${doc.filename}"? The chatbot will stop using it immediately.`)) return
    try {
      await api.deactivateDocument(token, doc.id)
      showNotice('ok', `"${doc.filename}" deactivated.`)
      await loadData()
    } catch (err) {
      showNotice('err', err.message)
    }
  }

  // --- Login gate ---
  if (!token) {
    return (
      <div className="max-w-md mx-auto mt-12 bg-white rounded-2xl border border-slate-200 shadow-sm p-8 text-center">
        <div className="w-12 h-12 rounded-2xl bg-indigo-50 text-indigo-600 flex items-center justify-center mx-auto mb-4">
          <Lock className="w-6 h-6" />
        </div>
        <h2 className="text-lg font-semibold text-slate-900">Admin Panel</h2>
        <p className="text-xs text-slate-500 mt-1 mb-5">
          Upload official PDF circulars and review unanswered student questions.
        </p>
        <form onSubmit={handleLogin} className="space-y-3">
          <input
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="Username"
            className="w-full border border-slate-300 rounded-xl px-4 py-2.5 text-sm outline-none focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500"
          />
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password"
            className="w-full border border-slate-300 rounded-xl px-4 py-2.5 text-sm outline-none focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500"
          />
          {authError && <p className="text-xs text-rose-600">{authError}</p>}
          <button
            type="submit"
            className="w-full bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl py-2.5 text-sm font-medium transition cursor-pointer"
          >
            Sign In
          </button>
        </form>
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Knowledge Base Management</h2>
          <p className="text-xs text-slate-500">
            Upload official PDF circulars — the AI indexes them automatically.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={loadData}
            className="px-3 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-medium text-slate-700 inline-flex items-center gap-1.5 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
          <button
            onClick={handleLogout}
            className="px-2.5 py-2 rounded-xl border border-slate-200 bg-white hover:bg-rose-50 hover:text-rose-700 text-xs text-slate-500 cursor-pointer"
          >
            <LogOut className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {notice && (
        <div
          className={`px-4 py-2.5 rounded-xl text-xs font-medium flex items-center gap-2 border ${
            notice.type === 'ok'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-700'
          }`}
        >
          {notice.type === 'ok' ? (
            <CheckCircle2 className="w-4 h-4 shrink-0" />
          ) : (
            <AlertTriangle className="w-4 h-4 shrink-0" />
          )}
          {notice.text}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Upload card */}
        <div className="bg-white rounded-2xl border border-dashed border-indigo-300 p-8 text-center shadow-sm">
          <div className="w-12 h-12 rounded-2xl bg-indigo-50 text-indigo-600 flex items-center justify-center mx-auto mb-3">
            <Upload className="w-6 h-6" />
          </div>
          <h3 className="text-sm font-semibold text-slate-900">Upload Official Circular (PDF)</h3>
          <p className="text-xs text-slate-500 mt-1 mb-5">
            Text-based PDFs only (scanned PDFs need OCR — out of scope). Max 20 MB.
            Re-uploading the same filename creates a new version.
          </p>
          <label className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-medium cursor-pointer transition">
            <Upload className="w-3.5 h-3.5" />
            {busy ? 'Processing...' : 'Choose PDF'}
            <input
              type="file"
              accept=".pdf,application/pdf"
              onChange={handleUpload}
              className="hidden"
              disabled={busy}
            />
          </label>
        </div>

        {/* Documents list */}
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-100 flex items-center gap-2">
            <FileText className="w-4 h-4 text-indigo-600" />
            <h3 className="text-sm font-semibold text-slate-900">Indexed Documents</h3>
          </div>
          <div className="divide-y divide-slate-100 max-h-[300px] overflow-y-auto">
            {documents.length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-400">
                No documents yet. Upload a circular to get started.
              </div>
            ) : (
              documents.map((doc) => (
                <div key={doc.id} className="p-4 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-slate-900 truncate">{doc.filename}</div>
                    <div className="text-[11px] text-slate-400">
                      v{doc.version ?? 1} · uploaded {doc.uploaded_at?.slice(0, 10) ?? '—'}
                      {doc.is_active === 0 && (
                        <span className="ml-2 px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 font-semibold">
                          inactive
                        </span>
                      )}
                    </div>
                  </div>
                  {doc.is_active !== 0 && (
                    <button
                      onClick={() => handleDeactivate(doc)}
                      className="p-2 rounded-lg text-slate-500 hover:bg-rose-50 hover:text-rose-700 cursor-pointer shrink-0"
                      title="Deactivate document"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Unanswered questions */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 flex items-center gap-2">
          <Inbox className="w-4 h-4 text-amber-600" />
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Unanswered Questions</h3>
            <p className="text-[11px] text-slate-500">
              Questions where CampusQuery had no verified answer — candidates for new documents.
            </p>
          </div>
        </div>
        <div className="divide-y divide-slate-100">
          {unanswered.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-400">
              All clear — every question found a verified answer.
            </div>
          ) : (
            unanswered.slice(0, 20).map((q, i) => (
              <div key={q.id ?? i} className="px-5 py-3 text-sm text-slate-800">
                “{q.question || q.query_text || q}”
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
