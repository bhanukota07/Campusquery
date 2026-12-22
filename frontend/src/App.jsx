
import { useState, useEffect, useRef } from "react";
import "./App.css";
import {
  chatWithCampusQuery,
  submitFeedback,
  getHealth,
  getAdminToken,
  setAdminToken,
  clearAdminToken,
} from "./services/api";
import AdminPanel from "./components/AdminPanel";
import PdfPreviewModal from "./components/PdfPreviewModal";

// Convert backend verification codes into student-friendly labels.
const getVerificationLabel = (status) => {
  const labels = {
    admin_verified: "Admin verified answer",
    official_page_claim: "Official website claim — not independently verified",
    official_page_claim_with_revision_warning:
      "Official website claim — revision warning",
    official_page_claim_verify_terms:
      "Official website claim — check applicable terms",
    official_page_claim_verify_current:
      "Current status needs confirmation",
    official_page_claim_caution:
      "Official website claim — use caution",
    not_verified_or_dynamic:
      "Unverified or dynamic information — confirm with college",
    document_match:
      "Relevant uploaded document found — check the source",
    unknown: "Verification status unavailable",
  };

  return labels[status] || labels.unknown;
};

const UI_COPY = {
  English: {
    headerTitle: "Student Help Desk",
    welcomeTitle: "Hello, Student!",
    welcomeSubtitle:
      "Welcome to CampusQuery. Ask me anything about college fees, certificates, timetables and hostel rules.",
    suggestionsTitle: "Suggested Questions",
    placeholder: "Ask your college-related question...",
    send: "Send ↑",
    sending: "Sending...",
    thinking: "Thinking... Please wait.",
    suggestedQuestions: [
      "What is the hostel fee?",
      "How can I get my bonafide certificate?",
      "What are the college timings?",
      "Where can I find the exam timetable?",
    ],
  },
  తెలుగు: {
    headerTitle: "విద్యార్థి సహాయ కేంద్రం",
    welcomeTitle: "నమస్కారం, విద్యార్థి!",
    welcomeSubtitle:
      "CampusQuery కు స్వాగతం. కళాశాల ఫీజులు, సర్టిఫికేట్లు, టైమ్‌టేబుల్స్ మరియు హాస్టల్ నియమాల గురించి ఏదైనా అడగండి.",
    suggestionsTitle: "సూచించిన ప్రశ్నలు",
    placeholder: "కళాశాలకు సంబంధించిన మీ ప్రశ్నను అడగండి...",
    send: "పంపండి ↑",
    sending: "పంపుతోంది...",
    thinking: "ఆలోచిస్తోంది... దయచేసి వేచి ఉండండి.",
    suggestedQuestions: [
      "హాస్టల్ ఫీజు ఎంత?",
      "బోనఫైడ్ సర్టిఫికేట్ ఎలా పొందాలి?",
      "కళాశాల సమయాలు ఏమిటి?",
      "పరీక్షల టైమ్‌టేబుల్ ఎక్కడ చూడాలి?",
    ],
  },
};

function App() {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [pendingQuestion, setPendingQuestion] = useState("");
  const [language, setLanguage] = useState("English");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const [view, setView] = useState("chat");
  const [adminToken, setAdminTokenState] = useState(getAdminToken());
  const [backendStatus, setBackendStatus] = useState({ online: true, aiReady: null });
  const [previewSource, setPreviewSource] = useState(null);

  const bottomRef = useRef(null);
  const copy = UI_COPY[language] || UI_COPY.English;

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading, pendingQuestion]);

  useEffect(() => {
    let active = true;
    getHealth()
      .then((h) => {
        if (active) {
          setBackendStatus({ online: true, aiReady: Boolean(h?.ai_module_integrated) });
        }
      })
      .catch(() => {
        if (active) {
          setBackendStatus({ online: false, aiReady: false });
        }
      });
    return () => {
      active = false;
    };
  }, []);

  // Send a question to the backend.
  const sendMessage = async (text) => {
    if (!text.trim() || isLoading) return;

    const userQuestion = text.trim();

    setQuestion("");
    setPendingQuestion(userQuestion);
    setError("");
    setIsLoading(true);

    try {
      const data = await chatWithCampusQuery(userQuestion);

      const newMessage = {
        question: data.question || userQuestion,
        answer: data.answer,
        grounded: data.grounded,
        answerStatus: data.answer_status || "unknown",
        sources: data.sources || [],
        note: data.note,
        feedback: null,
      };

      setMessages((previous) => [...previous, newMessage]);
      setBackendStatus((prev) => ({ ...prev, online: true }));
    } catch (err) {
      setError(
        err.message ||
          "Unable to connect to CampusQuery. Please try again."
      );

      setQuestion(userQuestion);
    } finally {
      setPendingQuestion("");
      setIsLoading(false);
    }
  };

  // Save feedback.
  const giveFeedback = async (messageIndex, value) => {
    const message = messages[messageIndex];

    if (!message || message.feedback) return;

    setMessages((previous) =>
      previous.map((msg, index) =>
        index === messageIndex
          ? { ...msg, feedback: value }
          : msg
      )
    );

    const firstSource = message.sources?.[0];

    try {
      await submitFeedback({
        question: message.question,
        answer: message.answer,
        rating: value === "helpful" ? 5 : 1,
        source_filename: firstSource?.filename || null,
        page_number: firstSource?.page_number || null,
      });
    } catch {
      // Feedback failure should not interrupt the chat.
    }
  };

  // Clear chat.
  const clearChat = () => {
    setMessages([]);
    setQuestion("");
    setError("");
  };

  return (
    <div className="app">
      <aside className="sidebar">
        <h2>🎓 CampusQuery</h2>
        <p className="tagline">Your College Assistant</p>

        <button className="new-chat" onClick={clearChat}>
          + New Chat
        </button>

        <nav className="side-nav">
          <button
            className={view === "chat" ? "active" : ""}
            onClick={() => setView("chat")}
          >
            💬 Ask a Question
          </button>

          <button
            className={view === "admin" ? "active" : ""}
            onClick={() => setView("admin")}
          >
            🛠️ Admin Panel
          </button>
        </nav>

        <div className="sidebar-bottom">
          <p>24/7 Student Support</p>
          <p>English • తెలుగు</p>
        </div>
      </aside>

      <main className="chat-area">
        {view === "admin" ? (
          <div className="admin-view">
          <AdminPanel
            token={adminToken}
            onLogin={(token) => {
              setAdminToken(token);
              setAdminTokenState(token);
            }}
            onLogout={() => {
              clearAdminToken();
              setAdminTokenState(null);
            }}
          />
          </div>
        ) : (
          <>
            <header className="topbar">
              <h3>{copy.headerTitle}</h3>

              <div className="topbar-right">
                <select
                  aria-label="Select language"
                  value={language}
                  onChange={(event) =>
                    setLanguage(event.target.value)
                  }
                >
                  <option value="English">English</option>
                  <option value="తెలుగు">తెలుగు</option>
                </select>

                <span className={backendStatus.online ? "status" : "status offline"}>
                  {backendStatus.online
                    ? backendStatus.aiReady === false
                      ? "● Online (Fallback)"
                      : "● Online"
                    : "● Offline"}
                </span>
              </div>
            </header>

            <section className="chat-content">
              {messages.length === 0 && !isLoading ? (
                <div className="welcome">
                  <div className="welcome-icon">🎓</div>

                  <h1>{copy.welcomeTitle}</h1>

                  <p>{copy.welcomeSubtitle}</p>

                  <h3>{copy.suggestionsTitle}</h3>

                  <div className="suggestions">
                    {copy.suggestedQuestions.map((item, index) => (
                      <button
                        key={index}
                        onClick={() => sendMessage(item)}
                        disabled={isLoading}
                      >
                        {item} →
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="messages">
                  {messages.map((message, index) => (
                    <div key={index}>
                      <div className="user-message">
                        {message.question}
                      </div>

                      <div className="bot-message">
                        <strong>🎓 CampusQuery</strong>

                        <p>{message.answer}</p>

                        {message.grounded &&
                          message.sources.length > 0 && (
                            <div className="source-card">
                              <strong>
                                📄 Information Sources
                              </strong>

                              {message.sources.map(
                                (source, sourceIndex) => (
                                  <div key={sourceIndex}>
                                    <p>
                                      <strong>Document:</strong>{" "}
                                      {source.filename}
                                    </p>

                                    <div className="source-meta-row">
                                      <span>
                                        {source.filename ===
                                        "Raghu College Knowledge Base"
                                          ? `FAQ entry ${source.page_number}`
                                          : `Page ${source.page_number}`}

                                        {source.score != null &&
                                          ` · match ${Math.round(
                                            source.score * 100
                                          )}%`}
                                      </span>

                                      {source.document_id != null && (
                                        <button
                                          type="button"
                                          className="view-source-btn"
                                          onClick={() => setPreviewSource(source)}
                                        >
                                          🔍 View Source
                                        </button>
                                      )}
                                    </div>

                                    {source.verification_status && (
                                      <p className="verification-label">
                                        <strong>Source status:</strong>{" "}
                                        {getVerificationLabel(
                                          source.verification_status
                                        )}
                                      </p>
                                    )}

                                    {source.passage && (
                                      <p>{source.passage}</p>
                                    )}

                                    {source.caution && (
                                      <p className="verification-label">
                                        <strong>Important note:</strong>{" "}
                                        {source.caution}
                                      </p>
                                    )}

                                    {sourceIndex <
                                      message.sources.length - 1 && (
                                      <hr />
                                    )}
                                  </div>
                                )
                              )}
                            </div>
                          )}

                        <p className="verification-label">
                          <strong>Answer status:</strong>{" "}
                          {getVerificationLabel(
                            message.answerStatus
                          )}
                        </p>

                        {message.note && (
                          <p className="backend-note">
                            {message.note}
                          </p>
                        )}

                        <div className="feedback">
                          <p>Was this answer helpful?</p>

                          <button
                            className={
                              message.feedback === "helpful"
                                ? "selected"
                                : ""
                            }
                            onClick={() =>
                              giveFeedback(index, "helpful")
                            }
                            disabled={!!message.feedback}
                          >
                            👍 Helpful
                          </button>

                          <button
                            className={
                              message.feedback === "not-helpful"
                                ? "selected"
                                : ""
                            }
                            onClick={() =>
                              giveFeedback(index, "not-helpful")
                            }
                            disabled={!!message.feedback}
                          >
                            👎 Not Helpful
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}

                  {isLoading && (
                    <div>
                      {pendingQuestion && (
                        <div className="user-message">
                          {pendingQuestion}
                        </div>
                      )}
                      <div className="bot-message">
                        <strong>🎓 CampusQuery</strong>
                        <p>{copy.thinking}</p>
                      </div>
                    </div>
                  )}

                  <div ref={bottomRef} />
                </div>
              )}
            </section>

            <div className="input-container">
              {error && (
                <p className="error-message">
                  ⚠️ {error}
                </p>
              )}

              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  sendMessage(question);
                }}
              >
                <input
                  type="text"
                  placeholder={copy.placeholder}
                  value={question}
                  onChange={(event) =>
                    setQuestion(event.target.value)
                  }
                  disabled={isLoading}
                />

                <button
                  type="submit"
                  disabled={!question.trim() || isLoading}
                >
                  {isLoading ? copy.sending : copy.send}
                </button>
              </form>

              <p>
                Selected language: {language} | Answers are
                retrieved from the backend.
              </p>
            </div>
          </>
        )}
      </main>

      {previewSource && (
        <PdfPreviewModal
          source={previewSource}
          verificationLabel={getVerificationLabel(
            previewSource.verification_status || "document_match"
          )}
          onClose={() => setPreviewSource(null)}
        />
      )}
    </div>
  );
}

export default App;
