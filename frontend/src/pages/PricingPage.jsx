import { useCallback, useEffect, useState } from "react";
import { request, send } from "../api.js";
import { downloadCsv } from "../csv.js";
import { can } from "../roles.js";

const money = (value) => value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const whole = (value) => Math.round(value).toLocaleString("en-US");
const range = (e) => `${e.value.toFixed(2)} (${e.low.toFixed(2)} to ${e.high.toFixed(2)})`;

export default function PricingPage({ role }) {
  const allowed = can.managePrices(role);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(
    () => request("/api/pricing").then(setData).catch((e) => setError(e.message)),
    []
  );
  useEffect(() => { load(); }, [load]);

  async function act(task) {
    setBusy(true);
    setError("");
    try {
      await task();
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const rows = data?.recommendations ?? [];
  const rules = data?.rules;

  return (
    <main>
      <header>
        <h1>Pricing</h1>
        {allowed && (
          <button disabled={busy} onClick={() => act(() => send("/api/pricing/run"))}>
            {busy ? "Working…" : "Recommend prices"}
          </button>
        )}
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p>Loading…</p>}

      {data && (
        <section className="card">
          <h2>How strongly demand reacts to price</h2>
          <table>
            <thead><tr><th>Category</th><th>Normal days (95% range)</th><th>During promotions</th><th>In plain words</th></tr></thead>
            <tbody>
              {data.elasticity.map((e) => (
                <tr key={e.category}>
                  <td>{e.category}</td>
                  <td>{range(e.baseline)}</td>
                  <td>{e.promotion ? range(e.promotion) : "–"}</td>
                  <td>1% dearer: about {Math.abs(e.baseline.value).toFixed(1)}% {e.baseline.value < 0 ? "fewer" : "more"} sales</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {data && !rows.length && (
        <p className="card">No recommendations yet. Train the forecast, then press “Recommend prices”.</p>
      )}

      {rows.length > 0 && (
        <section className="card">
          <div className="bar">
            <h2>Recommended prices</h2>
            <button onClick={() => downloadCsv("prices.csv", rows)}>Export CSV</button>
          </div>
          <table>
            <thead>
              <tr>
                <th>Product</th><th>Now</th><th>Recommended</th><th>Competitor</th>
                <th>Profit change, {rules.days} days</th><th>Revenue change</th><th>Decision</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.rec_id}>
                  <td>
                    {r.product_id} <span className="muted">{r.category}{r.mode === "clearance" ? ", clearance" : ""}</span>
                    {r.note && <div className="muted">{r.note}</div>}
                  </td>
                  <td>{money(r.current_price)}</td>
                  <td><strong>{money(r.recommended_price)}</strong></td>
                  <td>{money(r.competitor_price)}</td>
                  <td>{whole(r.profit_gain)}</td>
                  <td>{whole(r.revenue_gain)}</td>
                  <td>
                    {!allowed ? (
                      <span className="muted">{r.status}</span>
                    ) : r.status === "pending" ? (
                      <span className="actions">
                        {[["accepted", "Accept"], ["dismissed", "Dismiss"]].map(([status, label]) => (
                          <button key={status} disabled={busy}
                            onClick={() => act(() => send(`/api/pricing/${r.rec_id}`, { status }, "PATCH"))}>
                            {label}
                          </button>
                        ))}
                      </span>
                    ) : (
                      <button disabled={busy} title="Undo"
                        onClick={() => act(() => send(`/api/pricing/${r.rec_id}`, { status: "pending" }, "PATCH"))}>
                        {r.status === "accepted" ? "✓ Accepted" : "Dismissed"} (undo)
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="muted">
            Limits: at least {rules.margin_floor * 100}% margin, at most {rules.max_change * 100}% change,
            within {rules.competitor_band * 100}% of the competitor. Unit cost comes from your data, or is assumed
            to be 60% of price if the file had none. Gains are model estimates. Accepting records your decision; it does not change any price.
          </p>
        </section>
      )}
    </main>
  );
}
