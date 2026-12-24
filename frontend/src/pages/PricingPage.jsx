import { useCallback, useEffect, useState } from "react";
import { request, send } from "../api.js";
import { downloadCsv } from "../csv.js";
import { can } from "../roles.js";
import { Empty, ErrorAlert, Icon, Loading, PageHeader } from "../ui.jsx";

const money = (value) => value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const whole = (value) => Math.round(value).toLocaleString("en-US");
const signed = (value) => `${value > 0 ? "+" : ""}${whole(value)}`;
const tone = (value) => (Math.round(value) > 0 ? "up" : Math.round(value) < 0 ? "down" : "");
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
    <main className="page">
      <PageHeader title="Pricing" subtitle="Recommended prices and how demand responds to them.">
        {allowed && (
          <button className="primary" disabled={busy} onClick={() => act(() => send("/api/pricing/run"))}>
            <Icon name="refresh" size={16} />
            {busy ? "Working…" : "Recommend prices"}
          </button>
        )}
      </PageHeader>
      <ErrorAlert>{error}</ErrorAlert>
      {!data && !error && <Loading />}

      {data && !rows.length && (
        <Empty icon="pricing">No recommendations yet. Train the forecast, then press “Recommend prices”.</Empty>
      )}

      {rows.length > 0 && (
        <section className="card">
          <div className="card-header">
            <h2>Recommended prices</h2>
            <button onClick={() => downloadCsv("prices.csv", rows)}>
              <Icon name="download" size={16} /> Export CSV
            </button>
          </div>
          <div className="table-wrap">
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
                      <span className="strong">{r.product_id}</span>
                      <span className="sub">{r.category}{r.mode === "clearance" ? ", clearance" : ""}</span>
                      {r.note && <span className="sub">{r.note}</span>}
                    </td>
                    <td>{money(r.current_price)}</td>
                    <td className="strong">{money(r.recommended_price)}</td>
                    <td>{money(r.competitor_price)}</td>
                    <td className={tone(r.profit_gain)}>{signed(r.profit_gain)}</td>
                    <td className={tone(r.revenue_gain)}>{signed(r.revenue_gain)}</td>
                    <td>
                      {!allowed ? (
                        <span className="badge">{r.status}</span>
                      ) : r.status === "pending" ? (
                        <span className="tags" style={{ justifyContent: "flex-end", flexWrap: "nowrap", gap: 6 }}>
                          <button className="primary small" disabled={busy}
                            onClick={() => act(() => send(`/api/pricing/${r.rec_id}`, { status: "accepted" }, "PATCH"))}>
                            Accept
                          </button>
                          <button className="ghost small" disabled={busy}
                            onClick={() => act(() => send(`/api/pricing/${r.rec_id}`, { status: "dismissed" }, "PATCH"))}>
                            Dismiss
                          </button>
                        </span>
                      ) : (
                        <span className="tags" style={{ justifyContent: "flex-end", flexWrap: "nowrap", gap: 6 }}>
                          <span className={r.status === "accepted" ? "badge good" : "badge"}>
                            {r.status === "accepted" ? "Accepted" : "Dismissed"}
                          </span>
                          <button className="ghost small" disabled={busy}
                            onClick={() => act(() => send(`/api/pricing/${r.rec_id}`, { status: "pending" }, "PATCH"))}>
                            Undo
                          </button>
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="footnote">
            Limits: at least {rules.margin_floor * 100}% margin, at most {rules.max_change * 100}% change,
            within {rules.competitor_band * 100}% of the competitor. Clearance is for stock that would last more
            than {rules.surplus_multiple} times as long as usual for that product, or over {rules.dead_stock_days} days, and never raises a price. Unit cost comes from your data, or is assumed
            to be 60% of price if the file had none. Gains are model estimates. Accepting records your decision; it does not change any price.
          </p>
        </section>
      )}

      {data && (
        <section className="card">
          <div className="card-header"><h2>How strongly demand reacts to price</h2></div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Category</th><th>Normal days (95% range)</th><th>During promotions</th><th>In plain words</th></tr></thead>
              <tbody>
                {data.elasticity.map((e) => (
                  <tr key={e.category}>
                    <td className="strong">{e.category}</td>
                    <td>{range(e.baseline)}</td>
                    <td>{e.promotion ? range(e.promotion) : "–"}</td>
                    <td>
                      {e.clear
                        ? `1% dearer: about ${Math.abs(e.baseline.value).toFixed(1)}% fewer sales`
                        : "No clear effect, so no prices are recommended"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </main>
  );
}
