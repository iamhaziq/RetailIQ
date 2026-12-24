import { useCallback, useEffect, useState } from "react";
import { request, send } from "../api.js";
import { can } from "../roles.js";
import { Empty, ErrorAlert, Icon, Loading, PageHeader } from "../ui.jsx";

const TONE = { High: "risk", Medium: "soon", Low: "" };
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
    <main className="page narrow">
      <PageHeader title="Market news" subtitle="Headlines that may move demand in your categories.">
        {allowed && (
          <button className="primary" onClick={refresh} disabled={busy}>
            <Icon name="refresh" size={16} />
            {busy ? "Working…" : "Refresh news"}
          </button>
        )}
      </PageHeader>
      <ErrorAlert>{error}</ErrorAlert>
      <p className="alert good" role="status">{message}</p>

      {data?.adjustments.length > 0 && (
        <section className="card">
          <div className="card-header"><h2>Your forecast adjustments</h2></div>
          {data.adjustments.map((a) => (
            <div className="row list" key={a.adjustment_id}>
              <span className="tags">
                <span className="badge soon">{a.category} {a.percent > 0 ? "+" : ""}{a.percent}%</span>
                <span className="muted">{a.note}</span>
              </span>
              {allowed && (
                <button className="ghost small" disabled={busy}
                  onClick={() => act(() => send(`/api/news/adjustments/${a.adjustment_id}`, null, "DELETE"))}>
                  Remove
                </button>
              )}
            </div>
          ))}
        </section>
      )}

      <div className="segmented" role="group" aria-label="Impact">
        {["", ...Object.keys(TONE)].map((level) => (
          <button key={level} aria-pressed={impact === level} onClick={() => setImpact(level)}>{level || "All"}</button>
        ))}
      </div>

      {!data && !error && <Loading />}
      {data && !articles.length && <Empty icon="news">No articles to show. Press “Refresh news”.</Empty>}
      <div className="feed">
        {articles.map((a) => (
          <article className="card article" key={a.article_id}>
            <div className="tags">
              <span className={`badge ${TONE[a.impact_level]}`}>{a.impact_level} impact</span>
              <span className="muted">{[a.related_category, a.source, day(a.published_at)].filter(Boolean).join(" · ")}</span>
            </div>
            <h2><a href={a.url} target="_blank" rel="noreferrer">{a.headline}</a></h2>
            <p>{a.summary}</p>
            {allowed && form?.article_id !== a.article_id && (
              <div>
                <button className="small" onClick={() => setForm({ category: a.related_category, article_id: a.article_id, percent: "", note: "" })}>
                  Adjust forecast
                </button>
              </div>
            )}
            {form?.article_id === a.article_id && (
              <form className="filters adjust" onSubmit={save}>
                <label>
                  Change in demand (%)
                  <input type="number" min="-90" max="200" step="any" required autoFocus value={form.percent}
                    onChange={(e) => setForm({ ...form, percent: e.target.value })} />
                </label>
                <label className="wide">
                  Reason
                  <input maxLength={300} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
                </label>
                <button className="primary" disabled={busy}>Save for {form.category}</button>
                <button type="button" className="ghost" onClick={() => setForm(null)}>Cancel</button>
              </form>
            )}
          </article>
        ))}
      </div>
      <p className="footnote">Ratings and summaries are made by AI from headlines only. Open the article before acting.</p>
    </main>
  );
}
