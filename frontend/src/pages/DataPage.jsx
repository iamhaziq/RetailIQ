import { useCallback, useEffect, useState } from "react";
import { request } from "../api.js";
import { can } from "../roles.js";
import { ErrorAlert, Icon, PageHeader } from "../ui.jsx";

const REQUIRED = [
  "Date", "Store ID", "Product ID", "Category", "Region", "Inventory Level", "Units Sold", "Units Ordered",
  "Price", "Discount", "Competitor Pricing", "Weather Condition", "Holiday/Promotion", "Seasonality",
];

const day = (iso) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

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
    <main className="page narrow">
      <PageHeader title="Data" subtitle="The sales history behind every forecast and price." />
      {summary && (summary.rows ? (
        <div className="tiles">
          {[
            ["Sales rows", summary.rows.toLocaleString("en-US")],
            ["Products", summary.products],
            ["Stores", summary.stores],
          ].map(([label, value]) => (
            <div className="card tile" key={label}>
              <span className="tile-label">{label}</span>
              <strong>{value}</strong>
            </div>
          ))}
          <div className="card tile">
            <span className="tile-label">Latest sales</span>
            <strong>{day(summary.last_date)}</strong>
            <span className="tile-note">from {day(summary.first_date)}</span>
          </div>
        </div>
      ) : (
        <p className="card">No sales data yet.</p>
      ))}
      {can.importData(role) ? (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Upload a sales CSV</h2>
              <p className="muted">Up to 20 MB. Your file needs these columns; Unit Cost is optional.</p>
            </div>
          </div>
          <ul className="columns">
            {REQUIRED.map((name) => <li key={name}>{name}</li>)}
            <li className="optional">Unit Cost (optional)</li>
          </ul>
          <form onSubmit={upload}>
            <label className="drop">
              <Icon name="upload" size={24} />
              <strong>{file ? file.name : "Choose a CSV file or drop it here"}</strong>
              <input type="file" accept=".csv,text/csv" required aria-label="CSV file"
                onChange={(e) => setFile(e.target.files[0] ?? null)} />
            </label>
            <label className="check">
              <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
              Replace all current sales data, forecasts and price recommendations
            </label>
            <button className="primary" disabled={busy || !file || !agreed}>{busy ? "Uploading…" : "Upload"}</button>
          </form>
        </section>
      ) : (
        <p className="muted">Only an administrator can upload data.</p>
      )}
      <ErrorAlert>{error}</ErrorAlert>
      {result && (
        <>
          <div className="alert good" role="status">
            <Icon name="check" />
            <span>
              Imported {result.rows.toLocaleString("en-US")} rows for {result.products} products.{" "}
              Next: <a href="#forecast">train the forecast</a>.
            </span>
          </div>
          {result.warnings.map((w) => <div className="alert warn" key={w}><Icon name="alert" /><span>{w}</span></div>)}
        </>
      )}
    </main>
  );
}
