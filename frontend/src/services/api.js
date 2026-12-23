// Central API base for all backend calls.
// - Dev (npm run dev): leave VITE_API_BASE_URL unset -> relative "/api/v1",
//   proxied to the local FastAPI by the Vite dev-server proxy.
// - LAN/production build: VITE_API_BASE_URL=http://<server-ip>:8000 -> every
//   client on the network reaches the same central server from one build.
// Trailing slashes are stripped so "http://host:8000/" still yields
// clean "http://host:8000/api/v1/..." paths.
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/+$/, "");
const API = `${API_BASE_URL}/api/v1`;

const TOKEN_KEY = "campusquery_admin_token";

export const getAdminToken = () => localStorage.getItem(TOKEN_KEY);
export const setAdminToken = (token) => localStorage.setItem(TOKEN_KEY, token);
export const clearAdminToken = () => localStorage.removeItem(TOKEN_KEY);

// Friendly message for network-level failures (backend down, wrong IP,
// firewall). Distinct from HTTP error statuses below.
const UNREACHABLE_MESSAGE =
  "Cannot reach the CampusQuery server. Check that the backend is running and the API base URL is correct.";

async function request(path, { method = "GET", body, formData, auth = false } = {}) {
  const headers = {};
  if (auth) {
    const token = getAdminToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;
  }

  let payload;
  if (formData) {
    payload = formData;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(`${API}${path}`, {
      method,
      headers,
      body: payload,
    });
  } catch {
    const err = new Error(UNREACHABLE_MESSAGE);
    err.network = true;
    throw err;
  }

  if (response.status === 204) return null;

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data.detail;
    const message = Array.isArray(detail)
      ? detail.map((d) => d.msg).join("; ")
      : detail || `Request failed (${response.status})`;
    const err = new Error(message);
    err.status = response.status;
    throw err;
  }
  return data;
}

// ---------- health ----------
export const getHealth = () => request("/health");

// ---------- chat ----------
export const chatWithCampusQuery = (question, top_k = 3) =>
  request("/chat", { method: "POST", body: { question, top_k } });

// ---------- feedback ----------
export const submitFeedback = ({
  question,
  answer,
  rating,
  comment = null,
  source_filename = null,
  page_number = null,
}) =>
  request("/feedback", {
    method: "POST",
    body: { question, answer, rating, comment, source_filename, page_number },
  });

// ---------- admin auth ----------
export const adminLogin = (username, password) =>
  request("/admin/login", { method: "POST", body: { username, password } });

export const adminMe = () => request("/admin/me", { auth: true });

export const adminRegister = (username, password) =>
  request("/admin/register", { method: "POST", body: { username, password }, auth: true });

// ---------- documents ----------
export const listDocuments = ({ active_only, doc_key } = {}) => {
  const params = new URLSearchParams();
  if (active_only !== undefined && active_only !== null) params.set("active_only", active_only);
  if (doc_key) params.set("doc_key", doc_key);
  const qs = params.toString();
  return request(`/documents${qs ? `?${qs}` : ""}`);
};

export const getDocument = (id) => request(`/documents/${id}`);

export const getDocumentFileUrl = (id) => `${API}/documents/${encodeURIComponent(id)}/file`;

export const getDocumentPageUrl = (id, pageNumber, zoom = 1.5) =>
  `${API}/documents/${encodeURIComponent(id)}/pages/${pageNumber}?zoom=${zoom}`;

export const uploadDocument = (file, { doc_key = null, deactivate_previous = true } = {}) => {
  const formData = new FormData();
  formData.append("file", file);
  if (doc_key) formData.append("doc_key", doc_key);
  formData.append("deactivate_previous", String(deactivate_previous));
  return request("/documents/upload", { method: "POST", formData, auth: true });
};

export const setDocumentStatus = (id, is_active) =>
  request(`/documents/${id}/status`, { method: "PATCH", body: { is_active }, auth: true });

export const deleteDocument = (id) =>
  request(`/documents/${id}`, { method: "DELETE", auth: true });

// ---------- admin: unanswered + feedback ----------
export const listUnanswered = (resolved) => {
  const qs = resolved === undefined || resolved === null ? "" : `?resolved=${resolved}`;
  return request(`/admin/unanswered${qs}`, { auth: true });
};

export const setUnansweredResolved = (id, resolved) =>
  request(`/admin/unanswered/${id}`, { method: "PATCH", body: { resolved }, auth: true });

export const getUnansweredAnalytics = ({ search = "", status = "" } = {}) => {
  const params = new URLSearchParams();
  if (search.trim()) params.set("search", search.trim());
  if (status) params.set("status_filter", status);
  const qs = params.toString();
  return request(`/admin/unanswered/analytics${qs ? `?${qs}` : ""}`, { auth: true });
};

export const setUnansweredWorkflowStatus = (id, status) =>
  request(`/admin/unanswered/${id}/status`, { method: "PATCH", body: { status }, auth: true });

export const approveUnansweredQuestion = (id, payload) =>
  request(`/admin/unanswered/${id}/approve`, { method: "POST", body: payload, auth: true });

export const listApprovedAnswers = () =>
  request("/admin/approved-answers", { auth: true });

export const reindexApprovedAnswers = () =>
  request("/admin/approved-answers/reindex", { method: "POST", auth: true });

export const listFeedback = () => request("/feedback", { auth: true });
