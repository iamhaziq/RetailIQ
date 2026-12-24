import { useCallback, useEffect, useState } from "react";
import { request, send } from "../api.js";
import { can } from "../roles.js";

const MARK = { High: "▲", Medium: "●", Low: "○" };
const TONE = { High: "risk", Medium: "soon", Low: "muted" };
const day = (iso) => (iso ? new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" }) : "");

export default function NewsPage({ role }) {
  const allowed = can.manageNews(role);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [impact, setImpact] = useState("");
  const [form, setForm] = useState(null); // the article being adjusted for

  const load = useCallback(() => request("/api/news").then(setData).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);

  async function act(task) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await task();
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const refresh = () =>
    act(async () => {
      const { added } = await send("/api/news/refresh");
      setMessage(added ? `${added} new articles.` : "No new articles.");
    });

  const save = (event) => {
    event.preventDefault();
    act(async () => {
      await send("/api/news/adjustments", {
        category: form.category, percent: Number(form.percent), note: form.note, article_id: form.article_id,
      });
      setForm(null);
    });
  };

  const articles = (data?.articles ?? []).filter((a) => !impact || a.impact_level === impact);

  return (
    <main>
      <header>
        <h1>Market news</h1>
        {allowed && <button onClick={refresh} disabled={busy}>{busy ? "Working…" : "Refresh news"}</button>}
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      <p role="status">{message}</p>

      {data?.adjustments.length > 0 && (
        <section className="card">
          <h2>Your forecast adjustments</h2>
          {data.adjustments.map((a) => (
            <div className="bar" key={a.adjustment_id}>
              <span>{a.category}: {a.percent > 0 ? "+" : ""}{a.percent}% {a.note && `– ${a.note}`}</span>
              {allowed && (
                <button disabled={busy}
                  onClick={() => act(() => send(`/api/news/adjustments/${a.adjustment_id}`, null, "DELETE"))}>
                  Remove
                </button>
              )}
            </div>
          ))}
        </section>
      )}

      <div className="filters">
        <label>
          Impact
          <select value={impact} onChange={(e) => setImpact(e.target.value)}>
            <option value="">All</option>
            {Object.keys(MARK).map((level) => <option key={level}>{level}</option>)}
          </select>
        </label>
      </div>

      {data && !articles.length && <p className="card">No articles to show. Press “Refresh news”.</p>}
      {articles.map((a) => (
        <article className="card" key={a.article_id}>
          <div className={TONE[a.impact_level]}>{MARK[a.impact_level]} {a.impact_level} impact · {a.related_category}</div>
          <a href={a.url} target="_blank" rel="noreferrer">{a.headline}</a>
          <p>{a.summary}</p>
          <div className="bar">
            <span className="muted">{[a.source, day(a.published_at)].filter(Boolean).join(" · ")}</span>
            {allowed && (
              <button onClick={() => setForm({ category: a.related_category, article_id: a.article_id, percent: "", note: "" })}>
                Adjust forecast
              </button>
            )}
          </div>
          {form?.article_id === a.article_id && (
            <form className="filters" onSubmit={save}>
              <label>
                Change in demand (%)
                <input type="number" min="-90" max="200" step="any" required autoFocus value={form.percent}
                  onChange={(e) => setForm({ ...form, percent: e.target.value })} />
              </label>
              <label className="wide">
                Reason
                <input maxLength={300} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
              </label>
              <button disabled={busy}>Save for {form.category}</button>
              <button type="button" onClick={() => setForm(null)}>Cancel</button>
            </form>
          )}
        </article>
      ))}
      <p className="muted">Ratings and summaries are made by AI from headlines only. Open the article before acting.</p>
    </main>
  );
}
