import { useCallback, useEffect, useState } from "react";
import { request } from "../api.js";
import { can } from "../roles.js";

export default function DataPage({ role }) {
  const [summary, setSummary] = useState(null);
  const [file, setFile] = useState(null);
  const [agreed, setAgreed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  const load = useCallback(() => request("/api/summary").then(setSummary).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);

  async function upload(event) {
    event.preventDefault();
    const form = event.target;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const body = new FormData();
      body.append("file", file);
      setResult(await request("/api/import", { method: "POST", body }));
      form.reset();
      setFile(null);
      setAgreed(false);
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <h1>Data</h1>
      {summary && (
        <p className="card">
          {summary.rows
            ? `${summary.rows.toLocaleString("en-US")} sales rows, ${summary.products} products, ${summary.stores} stores, ${summary.first_date} to ${summary.last_date}.`
            : "No sales data yet."}
        </p>
      )}
      {can.importData(role) ? (
        <section className="card">
          <h2>Upload a sales CSV</h2>
          <p className="muted">
            Required columns: Date, Store ID, Product ID, Category, Region, Inventory Level, Units Sold,
            Units Ordered, Price, Discount, Competitor Pricing, Weather Condition, Holiday/Promotion,
            Seasonality. Optional: Unit Cost. Up to 20 MB.
          </p>
          <form onSubmit={upload}>
            <input type="file" accept=".csv,text/csv" required aria-label="CSV file"
              onChange={(e) => setFile(e.target.files[0] ?? null)} />
            <p>
              <label className="check">
                <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
                Replace all current sales data, forecasts and price recommendations
              </label>
            </p>
            <button disabled={busy || !file || !agreed}>{busy ? "Uploading…" : "Upload"}</button>
          </form>
        </section>
      ) : (
        <p className="muted">Only an administrator can upload data.</p>
      )}
      {error && <p className="error answer" role="alert">{error}</p>}
      {result && (
        <div className="card" role="status">
          <p>Imported {result.rows.toLocaleString("en-US")} rows for {result.products} products.</p>
          {result.warnings.map((w) => <p className="soon" key={w}>{w}</p>)}
          <p>Next: <a href="#forecast">train the forecast</a>.</p>
        </div>
      )}
    </main>
  );
}
