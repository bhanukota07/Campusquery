import { useState, useEffect, useRef } from "react";
import {
  AlertTriangle,
  ArrowUpRight,
  BarChart3,
  CheckCircle2,
  Database,
  Eye,
  FileText,
  GraduationCap,
  HelpCircle,
  Languages,
  Menu,
  MessageSquare,
  Plus,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  X,
} from "lucide-react";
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
import {
  getVerificationMeta,
  JUDGE_DEMO_EXAMPLES,
  UI_COPY,
} from "./utils/chatHelpers";

const FEATURE_CARDS = [
  {
    icon: Languages,
    title: "Multilingual AI",
    desc: "English, తెలుగు script & Tenglish queries with same-language responses.",
  },
  {
    icon: Search,
    title: "Semantic Search",
    desc: "MiniLM-L12-v2 + FAISS vector search with lexical fallback for tables.",
  },
  {
    icon: ShieldCheck,
    title: "Verified Retrieval",
    desc: "Distinguishes official claims, caution notices & unverified items.",
  },
  {
    icon: FileText,
    title: "PDF Source Previews",
    desc: "Inspect exact cited PDF pages with zoom and page navigation.",
  },
  {
    icon: BarChart3,
    title: "Unanswered Intelligence",
    desc: "Clusters repeated missing questions and tracks campus info gaps.",
  },
  {
    icon: Database,
    title: "Admin-Approved KB",
    desc: "Verified answers index directly into FAISS without overwriting FAQs.",
  },
  {
    icon: ThumbsUp,
    title: "Feedback Loop",
    desc: "Student ratings & source tracking continuously guide improvements.",
  },
];

function App() {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [pendingQuestion, setPendingQuestion] = useState("");
  const [language, setLanguage] = useState("English");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const [view, setView] = useState("chat");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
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

  const sendMessage = async (text) => {
    if (!text.trim() || isLoading) return;

    const userQuestion = text.trim();

    setView("chat");
    setMobileNavOpen(false);
    setQuestion("");
    setPendingQuestion(userQuestion);
    setError("");
    setIsLoading(true);

    try {
      const data = await chatWithCampusQuery(userQuestion);

      const newMessage = {
        question: data.question || userQuestion,
        answer: data.answer,
        grounded: Boolean(data.grounded),
        answerStatus: data.answer_status || "unknown",
        sources: data.sources || [],
        note: data.note,
        feedback: null,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      };

      setMessages((previous) => [...previous, newMessage]);
      setBackendStatus((prev) => ({ ...prev, online: true }));
    } catch (err) {
      setError(err.message || "Unable to connect to CampusQuery. Please try again.");
      setQuestion(userQuestion);
    } finally {
      setPendingQuestion("");
      setIsLoading(false);
    }
  };

  const giveFeedback = async (messageIndex, value) => {
    const message = messages[messageIndex];
    if (!message || message.feedback) return;

    setMessages((previous) =>
      previous.map((msg, index) =>
        index === messageIndex ? { ...msg, feedback: value } : msg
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

  const clearChat = () => {
    setMessages([]);
    setQuestion("");
    setError("");
    setView("chat");
    setMobileNavOpen(false);
  };

  return (
    <div className="app">
      {mobileNavOpen && (
        <div
          className="sidebar-backdrop"
          onClick={() => setMobileNavOpen(false)}
          aria-hidden="true"
        />
      )}

      <aside className={`sidebar ${mobileNavOpen ? "open" : ""}`}>
        <div className="brand-block">
          <div className="brand-icon">
            <GraduationCap size={20} />
          </div>
          <div>
            <h2>CampusQuery</h2>
            <p className="tagline">AI College Assistant</p>
          </div>
          <button
            type="button"
            className="mobile-close-nav"
            onClick={() => setMobileNavOpen(false)}
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <button type="button" className="new-chat" onClick={clearChat}>
          <Plus size={16} /> New Conversation
        </button>

        <nav className="side-nav" aria-label="Primary navigation">
          <button
            type="button"
            className={view === "chat" ? "active" : ""}
            onClick={() => {
              setView("chat");
              setMobileNavOpen(false);
            }}
          >
            <MessageSquare size={16} /> Ask Assistant
          </button>

          <button
            type="button"
            className={view === "admin" ? "active" : ""}
            onClick={() => {
              setView("admin");
              setMobileNavOpen(false);
            }}
          >
            <ShieldCheck size={16} /> Admin Console
          </button>
        </nav>

        <div className="sidebar-bottom">
          <p>Document-grounded answers</p>
          <p>Zero-hallucination fallback</p>
        </div>
      </aside>

      <main className="chat-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="mobile-menu-btn"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open menu"
            >
              <Menu size={18} />
            </button>
            <div>
              <h3>{view === "admin" ? "Admin Intelligence Console" : copy.headerTitle}</h3>
            </div>
          </div>

          <div className="topbar-right">
            {view === "chat" && (
              <div className="lang-select-wrap">
                <Languages size={14} />
                <select
                  aria-label="Select language"
                  value={language}
                  onChange={(event) => setLanguage(event.target.value)}
                >
                  <option value="English">English</option>
                  <option value="తెలుగు">తెలుగు</option>
                  <option value="Tenglish">Tenglish</option>
                </select>
              </div>
            )}

            <span className={backendStatus.online ? "status" : "status offline"}>
              <span className="status-dot" />
              {backendStatus.online
                ? backendStatus.aiReady === false
                  ? "API Online (Fallback)"
                  : "AI Ready"
                : "Offline"}
            </span>
          </div>
        </header>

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
            <section className="chat-content">
              {messages.length === 0 && !isLoading ? (
                <div className="welcome">
                  <div className="welcome-hero">
                    <div className="welcome-badge">
                      <Sparkles size={14} />
                      <span>Multilingual Campus AI · Grounded Retrieval</span>
                    </div>
                    <h1>{copy.welcomeTitle}</h1>
                    <p className="welcome-sub">{copy.welcomeSubtitle}</p>
                  </div>

                  <div className="demo-section">
                    <div className="section-heading">
                      <h2>{copy.demoTitle}</h2>
                      <p>{copy.demoSubtitle}</p>
                    </div>

                    <div className="suggestions">
                      {JUDGE_DEMO_EXAMPLES.map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          className="demo-card"
                          onClick={() => sendMessage(item.question)}
                          disabled={isLoading}
                        >
                          <div className="demo-card-top">
                            <span className="demo-badge">{item.badge}</span>
                            <ArrowUpRight size={15} className="demo-arrow" />
                          </div>
                          <div className="demo-question">{item.question}</div>
                          <div className="demo-hint">{item.hint}</div>
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="features-section">
                    <div className="section-heading">
                      <h2>{copy.featuresTitle}</h2>
                    </div>
                    <div className="features-grid">
                      {FEATURE_CARDS.map((feat) => {
                        const Icon = feat.icon;
                        return (
                          <div key={feat.title} className="feature-item">
                            <div className="feature-icon">
                              <Icon size={16} />
                            </div>
                            <div>
                              <strong>{feat.title}</strong>
                              <p>{feat.desc}</p>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>
              ) : (
                <div className="messages">
                  {messages.map((message, index) => {
                    const statusMeta = getVerificationMeta(message.answerStatus);
                    return (
                      <div key={index} className="message-pair">
                        <div className="user-message-row">
                          <div className="user-message">
                            <p>{message.question}</p>
                            {message.timestamp && (
                              <span className="msg-time">{message.timestamp}</span>
                            )}
                          </div>
                        </div>

                        <div className="bot-message">
                          <div className="bot-header">
                            <div className="bot-identity">
                              <span className="bot-avatar">
                                <GraduationCap size={14} />
                              </span>
                              <strong>CampusQuery AI</strong>
                            </div>
                            <span className={`verify-pill ${statusMeta.tone}`}>
                              {statusMeta.tone === "verified" && <CheckCircle2 size={13} />}
                              {statusMeta.tone === "caution" && <AlertTriangle size={13} />}
                              {statusMeta.tone === "unverified" && <HelpCircle size={13} />}
                              {statusMeta.label}
                            </span>
                          </div>

                          <p className="bot-answer-text">{message.answer}</p>

                          {!message.grounded && (
                            <div className="fallback-callout">
                              <AlertTriangle size={15} />
                              <span>
                                No verified evidence matched this query in the active knowledge base.
                                CampusQuery did not fabricate an answer and logged this question for admin review.
                              </span>
                            </div>
                          )}

                          {message.grounded && message.sources.length > 0 && (
                            <div className="source-card">
                              <div className="source-card-title">
                                <FileText size={14} />
                                <span>Information Sources ({message.sources.length})</span>
                              </div>

                              {message.sources.map((source, sourceIndex) => {
                                const srcMeta = source.verification_status
                                  ? getVerificationMeta(source.verification_status)
                                  : null;
                                return (
                                  <div key={sourceIndex} className="source-item">
                                    <div className="source-meta-row">
                                      <div className="source-doc-info">
                                        <strong>{source.filename}</strong>
                                        <span className="source-loc">
                                          {source.filename === "Raghu College Knowledge Base"
                                            ? `FAQ #${source.page_number}`
                                            : `Page ${source.page_number}`}
                                          {source.version ? ` · v${source.version}` : ""}
                                          {source.score != null &&
                                            ` · ${Math.round(source.score * 100)}% match`}
                                        </span>
                                      </div>

                                      {source.document_id != null && (
                                        <button
                                          type="button"
                                          className="view-source-btn"
                                          onClick={() => setPreviewSource(source)}
                                        >
                                          <Eye size={13} /> View Source
                                        </button>
                                      )}
                                    </div>

                                    {srcMeta && (
                                      <div className={`source-verify-tag ${srcMeta.tone}`}>
                                        {srcMeta.label}
                                      </div>
                                    )}

                                    {source.passage && (
                                      <p className="source-passage">{source.passage}</p>
                                    )}

                                    {source.caution && (
                                      <p className="source-caution">
                                        <AlertTriangle size={13} />
                                        <span>{source.caution}</span>
                                      </p>
                                    )}
                                  </div>
                                );
                              })}
                            </div>
                          )}

                          {message.note && <p className="backend-note">{message.note}</p>}

                          <div className="feedback">
                            <span>Was this helpful?</span>
                            <button
                              type="button"
                              className={message.feedback === "helpful" ? "selected" : ""}
                              onClick={() => giveFeedback(index, "helpful")}
                              disabled={!!message.feedback}
                            >
                              <ThumbsUp size={13} /> Helpful
                            </button>
                            <button
                              type="button"
                              className={message.feedback === "not-helpful" ? "selected" : ""}
                              onClick={() => giveFeedback(index, "not-helpful")}
                              disabled={!!message.feedback}
                            >
                              <ThumbsDown size={13} /> Not Helpful
                            </button>
                          </div>
                        </div>
                      </div>
                    );
                  })}

                  {isLoading && (
                    <div className="message-pair">
                      {pendingQuestion && (
                        <div className="user-message-row">
                          <div className="user-message">
                            <p>{pendingQuestion}</p>
                          </div>
                        </div>
                      )}
                      <div className="bot-message">
                        <div className="bot-header">
                          <div className="bot-identity">
                            <span className="bot-avatar">
                              <GraduationCap size={14} />
                            </span>
                            <strong>CampusQuery AI</strong>
                          </div>
                        </div>
                        <div className="typing-indicator">
                          <span className="typing-dots">
                            <i />
                            <i />
                            <i />
                          </span>
                          <span>{copy.thinking}</span>
                        </div>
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
                  <AlertTriangle size={14} /> {error}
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
                  onChange={(event) => setQuestion(event.target.value)}
                  disabled={isLoading}
                />

                <button type="submit" disabled={!question.trim() || isLoading}>
                  <Send size={15} />
                  <span>{isLoading ? copy.sending : copy.send}</span>
                </button>
              </form>

              <p className="input-footer">{copy.footerNote}</p>
            </div>
          </>
        )}
      </main>

      {previewSource && (
        <PdfPreviewModal
          source={previewSource}
          verificationLabel={
            getVerificationMeta(previewSource.verification_status || "document_match").label
          }
          onClose={() => setPreviewSource(null)}
        />
      )}
    </div>
  );
}

export default App;
