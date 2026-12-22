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

function DocumentsTab() {
  const [docs, setDocs] = useState([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);

  const load = useCallback(async () => {
    try {
      const data = await listDocuments();
      setDocs(data.documents || []);
    } catch (err) {
      setError(err.message);
    }
  }, []);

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
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const toggle = async (doc) => {
    try {
      await setDocumentStatus(doc.id, !doc.is_active);
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  const remove = async (doc) => {
    if (!window.confirm(`Delete "${doc.filename}" v${doc.version}?`)) return;
    try {
      await deleteDocument(doc.id);
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div>
      <form className="admin-upload" onSubmit={onUpload}>
        <input ref={fileRef} type="file" accept="application/pdf,.pdf" required />
        <button type="submit" disabled={busy}>
          {busy ? "Uploading..." : "Upload PDF"}
        </button>
      </form>
      {notice && <p className="admin-notice">{notice}</p>}
      {error && <p className="error-message">{error}</p>}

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
              <td colSpan="7">No documents uploaded yet.</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

function UnansweredTab() {
  const [items, setItems] = useState([]);
  const [showResolved, setShowResolved] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const data = await listUnanswered(showResolved ? true : false);
      setItems(data || []);
    } catch (err) {
      setError(err.message);
    }
  }, [showResolved]);

  useEffect(() => {
    load();
  }, [load]);

  const toggleResolved = async (item) => {
    try {
      await setUnansweredResolved(item.id, !item.resolved);
      await load();
    } catch (err) {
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
              <td colSpan="5">No unanswered questions.</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

function FeedbackTab() {
  const [items, setItems] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    listFeedback()
      .then(setItems)
      .catch((err) => setError(err.message));
  }, []);

  return (
    <div>
      {error && <p className="error-message">{error}</p>}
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
              <td colSpan="5">No feedback yet.</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

export default function AdminPanel({ token, onLogin, onLogout }) {
  const [tab, setTab] = useState("documents");

  if (!token) {
    return <LoginForm onLogin={onLogin} />;
  }

  return (
    <div className="admin-panel">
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
        <button className="logout-btn" onClick={onLogout}>
          Sign out
        </button>
      </div>

      <div className="admin-content">
        {tab === "documents" && <DocumentsTab />}
        {tab === "unanswered" && <UnansweredTab />}
        {tab === "feedback" && <FeedbackTab />}
      </div>
    </div>
  );
}
