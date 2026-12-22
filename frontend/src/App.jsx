
import { useState, useEffect, useRef } from "react";
import "./App.css";
import {
  chatWithCampusQuery,
  submitFeedback,
  getAdminToken,
  setAdminToken,
  clearAdminToken,
} from "./services/api";
import AdminPanel from "./components/AdminPanel";

function App() {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [language, setLanguage] = useState("English");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const [view, setView] = useState("chat");
  const [adminToken, setAdminTokenState] = useState(getAdminToken());

  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  const suggestedQuestions = [
    "What is the hostel fee?",
    "How can I get my bonafide certificate?",
    "What are the college timings?",
    "Where can I find the exam timetable?",
  ];

  // Send a message to the real backend
  const sendMessage = async (text) => {
    if (!text.trim() || isLoading) return;

    const userQuestion = text.trim();

    setQuestion("");
    setError("");
    setIsLoading(true);

    try {
      const data = await chatWithCampusQuery(userQuestion);

      const newMessage = {
        question: data.question || userQuestion,
        answer: data.answer,
        grounded: data.grounded,
        sources: data.sources || [],
        note: data.note,
        feedback: null,
      };

      setMessages((previous) => [...previous, newMessage]);
    } catch (err) {
      setError(
        err.message ||
          "Unable to connect to CampusQuery. Please try again."
      );

      setQuestion(userQuestion);
    } finally {
      setIsLoading(false);
    }
  };

  // Save feedback to the backend and reflect it in the current chat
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
      // Feedback is best-effort; don't disrupt the chat on failure.
    }
  };

  // Clear chat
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
          <h3>Student Help Desk</h3>

          <div className="topbar-right">
            <select
              value={language}
              onChange={(event) => setLanguage(event.target.value)}
            >
              <option value="English">English</option>
              <option value="తెలుగు">తెలుగు</option>
            </select>

            <span className="status">● Online</span>
          </div>
        </header>

        <section className="chat-content">
          {messages.length === 0 && !isLoading ? (
            <div className="welcome">
              <div className="welcome-icon">🎓</div>

              <h1>Hello, Student!</h1>

              <p>
                Welcome to CampusQuery. Ask me anything about
                college fees, certificates, timetables and hostel rules.
              </p>

              <h3>Suggested Questions</h3>

              <div className="suggestions">
                {suggestedQuestions.map((item, index) => (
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
                          <strong>📄 Information Sources</strong>

                          {message.sources.map((source, sourceIndex) => (
                            <div key={sourceIndex}>
                              <p>
                                <strong>Document:</strong>{" "}
                                {source.filename}
                              </p>

                              <span>
                                Page {source.page_number}
                                {source.score != null &&
                                  ` · match ${Math.round(source.score * 100)}%`}
                              </span>

                              {source.passage && (
                                <p>{source.passage}</p>
                              )}

                              {sourceIndex <
                                message.sources.length - 1 && <hr />}
                            </div>
                          ))}
                        </div>
                      )}

                    <small>
                      {message.grounded
                        ? "Answer supported by uploaded documents."
                        : "No verified supporting document was found."}
                    </small>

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
                      >
                        👎 Not Helpful
                      </button>
                    </div>
                  </div>
                </div>
              ))}

              {isLoading && (
                <div className="bot-message">
                  <strong>🎓 CampusQuery</strong>
                  <p>Thinking... Please wait.</p>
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
              placeholder="Ask your college-related question..."
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              disabled={isLoading}
            />

            <button
              type="submit"
              disabled={!question.trim() || isLoading}
            >
              {isLoading ? "Sending..." : "Send ↑"}
            </button>
          </form>

          <p>
            Selected language: {language} | Answers are retrieved
            from the backend.
          </p>
        </div>
        </>
        )}
      </main>
    </div>
  );
}

export default App;
