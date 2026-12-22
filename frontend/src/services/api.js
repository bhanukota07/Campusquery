// API client for CampusQuery backend (Member 2's FastAPI app).
// Dev: Vite proxies /api -> http://localhost:8000 (see vite.config.js)
// Prod: served same-origin by FastAPI or set VITE_API_BASE.
const API_BASE = import.meta.env.VITE_API_BASE || ''

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options)
  if (!res.ok) {
    let msg = `Request failed (${res.status})`
    try {
      const err = await res.json()
      if (err?.detail) msg = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail)
    } catch {
      // ignore json parse failure
    }
    throw new Error(msg)
  }
  return res.json()
}

export const api = {
  health: () => request('/api/health'),

  // POST /api/chat  { question } ->
  //   { matched, answer, sources:[{document,page,chunk_index}], hits:[...] }
  chat: (question) =>
    request('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    }),

  // POST /api/feedback  { question, helpful, chunk_id? }
  feedback: (payload) =>
    request('/api/feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  // POST /api/admin/login  { username, password } -> { token }
  adminLogin: (username, password) =>
    request('/api/admin/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    }),

  // GET /api/documents (admin) -> [{id, filename, version, uploaded_at, is_active, ...}]
  listDocuments: (token) =>
    request('/api/documents', { headers: { Authorization: `Bearer ${token}` } }),

  // POST /api/documents/upload (admin, multipart PDF)
  uploadDocument: (token, file) => {
    const formData = new FormData()
    formData.append('file', file)
    return request('/api/documents/upload', {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: formData,
    })
  },

  // DELETE /api/documents/{id} (admin) — deactivate version
  deactivateDocument: (token, id) =>
    request(`/api/documents/${id}`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` },
    }),

  // GET /api/admin/unanswered (admin)
  unanswered: (token) =>
    request('/api/admin/unanswered', { headers: { Authorization: `Bearer ${token}` } }),
}
