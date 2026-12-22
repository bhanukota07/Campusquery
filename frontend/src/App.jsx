
import { useState, useEffect, useRef } from "react";
import "./App.css";
import { chatWithCampusQuery } from "./services/api";

function App() {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [language, setLanguage] = useState("English");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");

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

  // Save feedback in the current chat
  const giveFeedback = (messageIndex, value) => {
    setMessages((previous) =>
      previous.map((message, index) =>
        index === messageIndex
          ? { ...message, feedback: value }
          : message
      )
    );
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

        <div className="sidebar-bottom">
          <p>24/7 Student Support</p>
          <p>English • తెలుగు</p>
        </div>
      </aside>

      <main className="chat-area">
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
      </main>
    </div>
  );
}

export default App;
