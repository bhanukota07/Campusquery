import { useCallback, useEffect, useRef, useState } from "react";
import {
  adminLogin,
  approveUnansweredQuestion,
  deleteDocument,
  getUnansweredAnalytics,
  listApprovedAnswers,
  listDocuments,
  listFeedback,
  reindexApprovedAnswers,
  setDocumentStatus,
  setUnansweredWorkflowStatus,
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
  const [search, setSearch] = useState("");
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

  const visibleDocs = docs.filter((d) => {
    const needle = search.trim().toLowerCase();
    if (!needle) return true;
    return (
      (d.filename || "").toLowerCase().includes(needle) ||
      (d.doc_key || "").toLowerCase().includes(needle)
    );
  });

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
      {docs.length > 0 && (
        <input
          className="table-search"
          type="search"
          placeholder="Search documents by file or key..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          aria-label="Search documents"
        />
      )}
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
          {visibleDocs.map((d) => (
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
          {visibleDocs.length === 0 && (
            <tr>
              <td colSpan="7" className="empty-state">
                {docs.length === 0 ? "No documents uploaded yet." : "No documents match this search."}
              </td>
            </tr>
          )}
        </tbody>
      </table>
      </div>
    </div>
  );
}

function UnansweredTab({ onChanged, onUnauthorized }) {
  const [analytics, setAnalytics] = useState(null);
  const [approvedList, setApprovedList] = useState([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [approvingCluster, setApprovingCluster] = useState(null);
  const [answerText, setAnswerText] = useState("");
  const [sourceName, setSourceName] = useState("Admin Verified Knowledge Base");
  const [verificationStatus, setVerificationStatus] = useState("admin_verified");
  const [cautionText, setCautionText] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [data, approved] = await Promise.all([
        getUnansweredAnalytics({ search, status: statusFilter }),
        listApprovedAnswers(),
      ]);
      setAnalytics(data);
      setApprovedList(approved || []);
    } catch (err) {
      if (err.status === 401) {
        onUnauthorized?.();
        return;
      }
      setError(err.message);
    }
  }, [search, statusFilter, onUnauthorized]);

  useEffect(() => {
    load();
  }, [load]);

  const setStatus = async (questionId, nextStatus) => {
    setError("");
    setNotice("");
    try {
      await setUnansweredWorkflowStatus(questionId, nextStatus);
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

  const openApprove = (cluster) => {
    setApprovingCluster(cluster);
    setAnswerText("");
    setSourceName("Admin Verified Knowledge Base");
    setVerificationStatus("admin_verified");
    setCautionText("");
    setError("");
    setNotice("");
  };

  const submitApprove = async (e) => {
    e.preventDefault();
    if (!approvingCluster || !answerText.trim()) return;
    setBusy(true);
    setError("");
    try {
      const targetId = approvingCluster.question_ids[0];
      await approveUnansweredQuestion(targetId, {
        answer: answerText.trim(),
        source_name: sourceName.trim() || "Admin Verified Knowledge Base",
        verification_status: verificationStatus,
        caution: cautionText.trim() || null,
      });
      setNotice("Approved answer saved and indexed into CampusQuery retrieval.");
      setApprovingCluster(null);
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

  const handleReindex = async () => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await reindexApprovedAnswers();
      setNotice(`Re-indexed ${res.reindexed} approved answer(s) safely.`);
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

  const clusters = analytics?.clusters || [];
  const topics = analytics?.top_topics || [];

  return (
    <div className="intel-wrap">
      {analytics && (
        <div className="intel-summary">
          <div className="intel-pill">Total: <strong>{analytics.total_unanswered}</strong></div>
          <div className="intel-pill warn">Pending: <strong>{analytics.pending_count}</strong></div>
          <div className="intel-pill">Reviewed: <strong>{analytics.reviewed_count}</strong></div>
          <div className="intel-pill ok">Resolved: <strong>{analytics.resolved_count}</strong></div>
          <div className="intel-pill">Dismissed: <strong>{analytics.dismissed_count}</strong></div>
        </div>
      )}

      {topics.length > 0 && (
        <div className="intel-topics">
          <span className="intel-topics-label">Top missing topics:</span>
          {topics.map((t) => (
            <span key={t.topic} className="topic-chip">
              {t.topic} ({t.count})
            </span>
          ))}
        </div>
      )}

      <div className="intel-controls">
        <input
          type="search"
          placeholder="Search unanswered questions..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          aria-label="Filter unanswered status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All statuses</option>
          <option value="pending">Pending</option>
          <option value="reviewed">Reviewed</option>
          <option value="resolved">Resolved</option>
          <option value="dismissed">Dismissed</option>
        </select>
        <button type="button" className="table-btn" onClick={handleReindex} disabled={busy}>
          ↻ Re-index Approved ({approvedList.length})
        </button>
      </div>

      {notice && <p className="admin-notice">{notice}</p>}
      {error && <p className="error-message">{error}</p>}

      {approvingCluster && (
        <form className="approve-card" onSubmit={submitApprove}>
          <h4>Approve Verified Answer</h4>
          <p className="approve-question">Question: {approvingCluster.representative_question}</p>
          <textarea
            rows={3}
            placeholder="Enter the verified answer (dates, fees, rules must match official sources)..."
            value={answerText}
            onChange={(e) => setAnswerText(e.target.value)}
            required
          />
          <div className="approve-row">
            <input
              type="text"
              placeholder="Source name (e.g. Accounts Circular 2026)"
              value={sourceName}
              onChange={(e) => setSourceName(e.target.value)}
              required
            />
            <select
              value={verificationStatus}
              onChange={(e) => setVerificationStatus(e.target.value)}
            >
              <option value="admin_verified">Admin Verified</option>
              <option value="official_page_claim">Official Page Claim</option>
              <option value="official_page_claim_verify_current">Verify Current Status</option>
              <option value="not_verified_or_dynamic">Not Verified / Dynamic</option>
            </select>
          </div>
          <input
            type="text"
            placeholder="Optional caution note (e.g. Subject to AY 2026-27 revision)"
            value={cautionText}
            onChange={(e) => setCautionText(e.target.value)}
          />
          <div className="approve-actions">
            <button type="submit" disabled={busy || !answerText.trim()}>
              {busy ? "Saving..." : "Save & Index Answer"}
            </button>
            <button
              type="button"
              className="table-btn"
              onClick={() => setApprovingCluster(null)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      <h3 className="admin-section-title">Grouped Unanswered Questions</h3>
      <div className="table-wrap">
        <table className="admin-table">
          <thead>
            <tr>
              <th>Question Cluster</th>
              <th>Topic</th>
              <th>Freq</th>
              <th>Latest Asked</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {clusters.map((cl) => {
              const primaryId = cl.question_ids[0];
              return (
                <tr key={cl.question_ids.join("-")}>
                  <td>
                    <div>{cl.representative_question}</div>
                    {cl.frequency > 1 && (
                      <small className="cluster-sub">
                        {cl.frequency} similar questions grouped
                      </small>
                    )}
                  </td>
                  <td><span className="topic-chip">{cl.topic}</span></td>
                  <td><strong>{cl.frequency}x</strong></td>
                  <td>{new Date(cl.latest_asked_at).toLocaleString()}</td>
                  <td><span className={`status-tag ${cl.status}`}>{cl.status}</span></td>
                  <td className="action-cell">
                    {cl.status !== "resolved" && (
                      <button
                        type="button"
                        className="table-btn"
                        onClick={() => openApprove(cl)}
                      >
                        Approve
                      </button>
                    )}
                    {cl.status === "pending" && (
                      <button
                        type="button"
                        className="table-btn"
                        onClick={() => setStatus(primaryId, "reviewed")}
                      >
                        Review
                      </button>
                    )}
                    {cl.status !== "dismissed" && cl.status !== "resolved" && (
                      <button
                        type="button"
                        className="table-btn danger"
                        onClick={() => setStatus(primaryId, "dismissed")}
                      >
                        Dismiss
                      </button>
                    )}
                    {(cl.status === "dismissed" || cl.status === "resolved") && (
                      <button
                        type="button"
                        className="table-btn"
                        onClick={() => setStatus(primaryId, "pending")}
                      >
                        Reopen
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
            {clusters.length === 0 && (
              <tr>
                <td colSpan="6" className="empty-state">No unanswered questions match this filter.</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {approvedList.length > 0 && (
        <>
          <h3 className="admin-section-title" style={{ marginTop: 22 }}>
            Admin-Approved & Indexed Answers ({approvedList.length})
          </h3>
          <div className="table-wrap">
            <table className="admin-table">
              <thead>
                <tr>
                  <th>Question</th>
                  <th>Verified Answer</th>
                  <th>Source</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {approvedList.map((a) => (
                  <tr key={a.id}>
                    <td>{a.question}</td>
                    <td>{a.answer}</td>
                    <td>{a.source_name}</td>
                    <td><span className="status-tag resolved">{a.verification_status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

function FeedbackTab({ onUnauthorized }) {
  const [items, setItems] = useState([]);
  const [search, setSearch] = useState("");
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
      {items.length > 0 && (
        <input
          className="table-search"
          type="search"
          placeholder="Search feedback by question or source..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          aria-label="Search feedback"
        />
      )}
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
          {items
            .filter((f) => {
              const needle = search.trim().toLowerCase();
              if (!needle) return true;
              return (
                (f.question || "").toLowerCase().includes(needle) ||
                (f.source_filename || "").toLowerCase().includes(needle)
              );
            })
            .map((f) => (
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
      const [docsRes, analytics, feedback] = await Promise.all([
        listDocuments(),
        getUnansweredAnalytics(),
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
        unanswered: analytics?.pending_count ?? 0,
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
