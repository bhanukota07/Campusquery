import { useCallback, useEffect, useRef, useState } from "react";
import {
  adminLogin,
  deleteDocument,
  listDocuments,
  listFeedback,
  listUnanswered,
  setDocumentStatus,
  setUnansweredResolved,
  uploadDocument,
} from "../services/api";

function LoginForm({ onLogin }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const data = await adminLogin(username.trim(), password);
      onLogin(data.access_token);
    } catch (err) {
      setError(err.message || "Login failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="admin-login">
      <h2>Admin Login</h2>
      <form onSubmit={submit}>
        <input
          type="text"
          placeholder="Username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          required
        />
        <input
          type="password"
          placeholder="Password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        {error && <p className="error-message">{error}</p>}
        <button type="submit" disabled={busy}>
          {busy ? "Signing in..." : "Sign In"}
        </button>
      </form>
    </div>
  );
}

function DocumentsTab({ onChanged, onUnauthorized }) {
  const [docs, setDocs] = useState([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [fileName, setFileName] = useState("");
  const fileRef = useRef(null);

  const load = useCallback(async () => {
    try {
      const data = await listDocuments();
      setDocs(data.documents || []);
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized?.();
        return;
      }
      setError(err.message);
    }
  }, [onUnauthorized]);

  useEffect(() => {
    load();
  }, [load]);

  const onUpload = async (e) => {
    e.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!file) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const doc = await uploadDocument(file);
      setNotice(`Uploaded ${doc.filename} (v${doc.version}, ${doc.chunk_count} chunks).`);
      fileRef.current.value = "";
      setFileName("");
      await load();
      onChanged?.();
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized?.();
        return;
      }
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const toggle = async (doc) => {
    try {
      await setDocumentStatus(doc.id, !doc.is_active);
      await load();
      onChanged?.();
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized?.();
        return;
      }
      setError(err.message);
    }
  };

  const remove = async (doc) => {
    if (!window.confirm(`Delete "${doc.filename}" v${doc.version}?`)) return;
    try {
      await deleteDocument(doc.id);
      await load();
      onChanged?.();
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized?.();
        return;
      }
      setError(err.message);
    }
  };

  return (
    <div>
      <form className="admin-upload" onSubmit={onUpload}>
        <input
          ref={fileRef}
          id="doc-file-input"
          className="file-input-hidden"
          type="file"
          accept="application/pdf,.pdf"
          required
          onChange={(e) => setFileName(e.target.files?.[0]?.name || "")}
        />
        <label className="file-btn" htmlFor="doc-file-input">
          📄 Choose PDF
        </label>
        <span className="file-name">{fileName || "No file chosen"}</span>
        <button type="submit" disabled={busy || !fileName}>
          {busy ? "Uploading..." : "Upload"}
        </button>
      </form>
      {notice && <p className="admin-notice">{notice}</p>}
      {error && <p className="error-message">{error}</p>}

      <h3 className="admin-section-title">Uploaded Documents</h3>
      <div className="table-wrap">
      <table className="admin-table">
        <thead>
          <tr>
            <th>File</th>
            <th>Key</th>
            <th>Ver</th>
            <th>Pages</th>
            <th>Chunks</th>
            <th>Active</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {docs.map((d) => (
            <tr key={d.id}>
              <td>{d.filename}</td>
              <td>{d.doc_key}</td>
              <td>{d.version}</td>
              <td>{d.page_count}</td>
              <td>{d.chunk_count ?? "-"}</td>
              <td>{d.is_active ? "Yes" : "No"}</td>
              <td>
                <button className="table-btn" onClick={() => toggle(d)}>
                  {d.is_active ? "Deactivate" : "Activate"}
                </button>
                <button className="table-btn danger" onClick={() => remove(d)}>
                  Delete
                </button>
              </td>
            </tr>
          ))}
          {docs.length === 0 && (
            <tr>
              <td colSpan="7" className="empty-state">No documents uploaded yet.</td>
            </tr>
          )}
        </tbody>
      </table>
      </div>
    </div>
  );
}

function UnansweredTab({ onChanged, onUnauthorized }) {
  const [items, setItems] = useState([]);
  const [showResolved, setShowResolved] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const data = await listUnanswered(showResolved ? true : false);
      setItems(data || []);
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized?.();
        return;
      }
      setError(err.message);
    }
  }, [showResolved, onUnauthorized]);

  useEffect(() => {
    load();
  }, [load]);

  const toggleResolved = async (item) => {
    try {
      await setUnansweredResolved(item.id, !item.resolved);
      await load();
      onChanged?.();
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized?.();
        return;
      }
      setError(err.message);
    }
  };

  return (
    <div>
      <label className="admin-filter">
        <input
          type="checkbox"
          checked={showResolved}
          onChange={(e) => setShowResolved(e.target.checked)}
        />{" "}
        Show resolved only
      </label>
      {error && <p className="error-message">{error}</p>}

      <h3 className="admin-section-title">Questions the bot could not answer</h3>
      <div className="table-wrap">
      <table className="admin-table">
        <thead>
          <tr>
            <th>Question</th>
            <th>Reason</th>
            <th>Asked</th>
            <th>Resolved</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id}>
              <td>{item.question}</td>
              <td>{item.reason}</td>
              <td>{new Date(item.created_at).toLocaleString()}</td>
              <td>{item.resolved ? "Yes" : "No"}</td>
              <td>
                <button className="table-btn" onClick={() => toggleResolved(item)}>
                  {item.resolved ? "Reopen" : "Mark resolved"}
                </button>
              </td>
            </tr>
          ))}
          {items.length === 0 && (
            <tr>
              <td colSpan="5" className="empty-state">No unanswered questions.</td>
            </tr>
          )}
        </tbody>
      </table>
      </div>
    </div>
  );
}

function FeedbackTab({ onUnauthorized }) {
  const [items, setItems] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    listFeedback()
      .then(setItems)
      .catch((err) => {
        if (err.status === 401) {
          onUnauthorized?.();
          return;
        }
        setError(err.message);
      });
  }, [onUnauthorized]);

  return (
    <div>
      {error && <p className="error-message">{error}</p>}

      <h3 className="admin-section-title">Student Feedback</h3>
      <div className="table-wrap">
      <table className="admin-table">
        <thead>
          <tr>
            <th>Question</th>
            <th>Rating</th>
            <th>Comment</th>
            <th>Source</th>
            <th>When</th>
          </tr>
        </thead>
        <tbody>
          {items.map((f) => (
            <tr key={f.id}>
              <td>{f.question}</td>
              <td>{"★".repeat(f.rating)}{"☆".repeat(5 - f.rating)}</td>
              <td>{f.comment || "-"}</td>
              <td>{f.source_filename ? `${f.source_filename} p${f.page_number ?? "?"}` : "-"}</td>
              <td>{new Date(f.created_at).toLocaleString()}</td>
            </tr>
          ))}
          {items.length === 0 && (
            <tr>
              <td colSpan="5" className="empty-state">No feedback yet.</td>
            </tr>
          )}
        </tbody>
      </table>
      </div>
    </div>
  );
}

export default function AdminPanel({ token, onLogin, onLogout }) {
  const [tab, setTab] = useState("documents");
  const [stats, setStats] = useState({
    docs: 0,
    activeDocs: 0,
    unanswered: 0,
    feedback: 0,
    avgRating: null,
  });

  const refreshStats = useCallback(async () => {
    try {
      const [docsRes, unanswered, feedback] = await Promise.all([
        listDocuments(),
        listUnanswered(),
        listFeedback(),
      ]);
      const docs = docsRes.documents || [];
      const fbList = feedback || [];
      const avgRating = fbList.length
        ? (fbList.reduce((acc, f) => acc + (f.rating || 0), 0) / fbList.length).toFixed(1)
        : null;
      setStats({
        docs: docs.length,
        activeDocs: docs.filter((d) => d.is_active).length,
        unanswered: (unanswered || []).filter((u) => !u.resolved).length,
        feedback: fbList.length,
        avgRating,
      });
    } catch (err) {
      if (err?.status === 401) {
        onLogout?.();
      }
    }
  }, [onLogout]);

  useEffect(() => {
    if (token) refreshStats();
  }, [token, refreshStats]);

  if (!token) {
    return <LoginForm onLogin={onLogin} />;
  }

  return (
    <div className="admin-panel">
      <div className="admin-header">
        <div>
          <h2>Admin Dashboard</h2>
          <p>Manage documents, review unanswered questions and feedback.</p>
        </div>
        <button className="logout-btn" onClick={onLogout}>
          Sign out
        </button>
      </div>

      <div className="admin-stats">
        <div className="stat-card">
          <span className="stat-value">{stats.docs}</span>
          <span className="stat-label">Documents</span>
          <span className="stat-sub">{stats.activeDocs} active</span>
        </div>
        <div className="stat-card warn">
          <span className="stat-value">{stats.unanswered}</span>
          <span className="stat-label">Unanswered</span>
          <span className="stat-sub">need review</span>
        </div>
        <div className="stat-card">
          <span className="stat-value">{stats.feedback}</span>
          <span className="stat-label">Feedback</span>
          <span className="stat-sub">
            {stats.avgRating ? `${stats.avgRating} ★ avg` : "student ratings"}
          </span>
        </div>
      </div>

      <div className="admin-tabs">
        {[
          ["documents", "Documents"],
          ["unanswered", "Unanswered"],
          ["feedback", "Feedback"],
        ].map(([key, label]) => (
          <button
            key={key}
            className={tab === key ? "active" : ""}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="admin-content">
        {tab === "documents" && <DocumentsTab onChanged={refreshStats} onUnauthorized={onLogout} />}
        {tab === "unanswered" && <UnansweredTab onChanged={refreshStats} onUnauthorized={onLogout} />}
        {tab === "feedback" && <FeedbackTab onUnauthorized={onLogout} />}
      </div>
    </div>
  );
}
