import { useState } from "react";
import { send } from "../api.js";
import { ErrorAlert, Icon, PageHeader } from "../ui.jsx";

const EXAMPLES = [
  "What should I do first this week?",
  "Which items might run out if my supplier takes 5 days?",
  "Where can I raise or lower prices?",
  "Is there any news I should worry about?",
];

export default function AssistantPage() {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function ask(text) {
    if (busy || text.trim().length < 3) return;
    setBusy(true);
    setError("");
    try {
      const reply = await send("/api/assistant", { question: text });
      setTurns((t) => [{ question: text, ...reply }, ...t]);
      setQuestion("");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="page narrow">
      <PageHeader title="Assistant"
        subtitle="Answers come from your forecasts, stock, prices and news. Each question is answered on its own." />
      <form className="card composer" onSubmit={(e) => { e.preventDefault(); ask(question); }}>
        <input value={question} maxLength={1000} aria-label="Your question" placeholder="Ask about stock, prices or demand…"
          autoFocus onChange={(e) => setQuestion(e.target.value)} />
        <button className="primary" disabled={busy || question.trim().length < 3}>
          <Icon name="send" size={16} />
          {busy ? "Thinking…" : "Ask"}
        </button>
      </form>
      <div className="chips">
        {EXAMPLES.map((text) => <button key={text} disabled={busy} onClick={() => ask(text)}>{text}</button>)}
      </div>
      <ErrorAlert>{error}</ErrorAlert>
      {busy && <p className="card thinking" role="status">Looking through your data…</p>}
      {turns.map((t, i) => (
        <section className="card" key={turns.length - i}>
          <h2>{t.question}</h2>
          <p className="answer">{t.answer}</p>
          <p className="footnote">
            Data used: {t.sources.length ? t.sources.map((s) => s.replace("get_", "")).join(", ") : "none"} · {t.model}
          </p>
        </section>
      ))}
    </main>
  );
}
