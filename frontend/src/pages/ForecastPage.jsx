import { useEffect, useState } from "react";
import {
  Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { getForecast, request, trainForecast } from "../api.js";
import { downloadCsv } from "../csv.js";
import ReorderTable from "./ReorderTable.jsx";
import { can } from "../roles.js";
import { Empty, ErrorAlert, Icon, Loading, PageHeader } from "../ui.jsx";

const percent = (value) => `${(value * 100).toFixed(1)}%`;
const count = (value) => Math.round(value).toLocaleString("en-US");
const shortDate = (iso) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" });

function Select({ label, value, onChange, options, all }) {
  return (
    <label>
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {all && <option value="">{all}</option>}
        {options.map((option) => (
          <option key={option} value={option}>{option}</option>
        ))}
      </select>
    </label>
  );
}

function Tile({ label, value, note, featured }) {
  return (
    <div className={featured ? "card tile featured" : "card tile"}>
      <span className="tile-label">{label}</span>
      <strong>{value}</strong>
      <span className="tile-note">{note}</span>
    </div>
  );
}

function ChartTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="card tooltip">
      <strong>{shortDate(point.date)}</strong>
      {point.actual != null && <div>Sold: {count(point.actual)}</div>}
      {point.p50 != null && point.actual == null && (
        <>
          <div>Forecast: {count(point.p50)}</div>
          {point.adjusted != null && point.adjusted !== point.p50 && (
            <div>With your adjustments: {count(point.adjusted)}</div>
          )}
          <div className="muted">Likely range: {count(point.p10)} to {count(point.p90)}</div>
        </>
      )}
    </div>
  );
}

export default function ForecastPage({ role }) {
  const [filters, setFilters] = useState({ category: "", product_id: "", store_id: "", horizon: "14" });
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [training, setTraining] = useState(false);
  const [version, setVersion] = useState(0);
  const [adjustments, setAdjustments] = useState([]);

  useEffect(() => {
    request("/api/news").then((body) => setAdjustments(body.adjustments)).catch(() => {});
  }, []);

  useEffect(() => {
    let current = true; // ignore a slow reply to an earlier choice
    getForecast(filters)
      .then((body) => current && (setData(body), setError("")))
      .catch((e) => current && setError(e.message));
    return () => { current = false; };
  }, [filters, version]);

  const set = (key) => (value) =>
    setFilters((f) => ({ ...f, [key]: value, ...(key === "category" && { product_id: "" }) }));

  async function train() {
    setTraining(true);
    setError("");
    try {
      await trainForecast();
      setVersion((v) => v + 1);
    } catch (e) {
      setError(e.message);
    } finally {
      setTraining(false);
    }
  }

  const options = data?.options;
  const run = data?.run;
  const categories = [...new Set(options?.products.map((p) => p.category))].sort();
  const products = (options?.products ?? [])
    .filter((p) => !filters.category || p.category === filters.category)
    .map((p) => p.product_id);
  const accuracy = run?.metrics.horizons.find((h) => String(h.horizon) === filters.horizon);
  const grouped = !(filters.product_id && filters.store_id);

  const history = data?.history ?? [];
  const points = history.map((h, i) => ({
    ...h,
    // Start the forecast line where the actual line ends.
    ...(i === history.length - 1 && data.forecast.length && { p50: h.actual }),
  }));
  points.push(...(data?.forecast ?? []).map((f) => ({ ...f, range: [f.p10, f.p90] })));
  const total = (data?.forecast ?? []).reduce((sum, f) => sum + f.p50, 0);

  const adjustedTotal = (data?.forecast ?? []).reduce((sum, f) => sum + (f.adjusted ?? f.p50), 0);
  const adjusted = Math.round(adjustedTotal) !== Math.round(total);
  const optional = (value) => (value == null ? "–" : percent(value));

  return (
    <main className="page">
      <PageHeader title="Demand forecast"
        subtitle={run && `Sales data up to ${shortDate(run.data_through)} ${run.data_through.slice(0, 4)}`}>
        {can.trainForecast(role) && (
          <button className="primary" onClick={train} disabled={training}>
            <Icon name="refresh" size={16} />
            {training ? "Training…" : run ? "Retrain forecast" : "Train forecast"}
          </button>
        )}
      </PageHeader>

      <ErrorAlert>{error}</ErrorAlert>
      {!data && !error && <Loading />}
      {data && !run && <Empty icon="forecast">No forecast yet. Import sales data, then press “Train forecast”.</Empty>}

      {run && (
        <>
          <div className="filters">
            <Select label="Category" value={filters.category} onChange={set("category")} options={categories} all="All categories" />
            <Select label="Product" value={filters.product_id} onChange={set("product_id")} options={products} all="All products" />
            <Select label="Store" value={filters.store_id} onChange={set("store_id")} options={options.stores} all="All stores" />
            <Select label="Days ahead" value={filters.horizon} onChange={set("horizon")} options={["7", "14", "28"]} />
          </div>

          <div className="tiles">
            <Tile featured label={`Expected sales, next ${filters.horizon} days`} value={count(adjusted ? adjustedTotal : total)}
              note={adjusted ? `units with your adjustments (model: ${count(total)})` : "units"} />
            <Tile label="Model error (WAPE)" value={percent(accuracy.model_wape)} note="when prices are known in advance" />
            <Tile label="Error if prices unknown" value={optional(accuracy.model_wape_unchanged)}
              note={accuracy.model_wape_unchanged == null ? "retrain to measure" : "assuming prices stay as they are"} />
            <Tile label="Seasonal-naive error" value={percent(accuracy.naive_wape)} note="“same day last week” baseline" />
            <Tile label="Range hit rate" value={percent(data.coverage)} note="in past tests, target 80%" />
          </div>

          {adjustments
            .filter((a) => !filters.category || a.category === filters.category)
            .map((a) => (
              <div className="alert warn" key={a.adjustment_id}>
                <Icon name="info" />
                <span>
                  Your adjustment: {a.category} {a.percent > 0 ? "+" : ""}{a.percent}%{a.note && ` (${a.note})`}.
                  The chart’s range and the accuracy figures are for the model alone.
                </span>
              </div>
            ))}

          <section className="card">
            <div className="card-header">
              <h2>Daily units sold and forecast</h2>
              <div className="legend">
                <span><i /> Sold</span>
                <span><i className="forecast" /> Forecast</span>
                <span><i className="range" /> Likely range (80%)</span>
                {adjusted && <span><i className="dashed" /> With your adjustments</span>}
              </div>
            </div>
            <ResponsiveContainer width="100%" height={340}>
              <ComposedChart data={points} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="sold" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="var(--actual)" stopOpacity={0.14} />
                    <stop offset="100%" stopColor="var(--actual)" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="var(--grid)" vertical={false} />
                <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={40} axisLine={false} tickLine={false} tickMargin={10}
                  tick={{ fill: "var(--faint)", fontSize: 12 }} />
                <YAxis tickFormatter={count} axisLine={false} tickLine={false} width={52} tick={{ fill: "var(--faint)", fontSize: 12 }} />
                <Tooltip content={<ChartTooltip />} cursor={{ stroke: "var(--line-strong)" }} />
                {history.length > 0 && <ReferenceLine x={history[history.length - 1].date} stroke="var(--line-strong)" strokeDasharray="3 3" />}
                <Area dataKey="actual" stroke="none" fill="url(#sold)" activeDot={false} isAnimationActive={false} />
                <Area dataKey="range" stroke="none" fill="var(--forecast)" fillOpacity={0.18} isAnimationActive={false} />
                <Line dataKey="actual" stroke="var(--actual)" strokeWidth={2} dot={false} isAnimationActive={false} />
                <Line dataKey="p50" stroke="var(--forecast)" strokeWidth={2.5} dot={false} isAnimationActive={false} />
                {adjusted && (
                  <Line dataKey="adjusted" stroke="var(--forecast)" strokeWidth={2} strokeDasharray="5 4" dot={false} isAnimationActive={false} />
                )}
              </ComposedChart>
            </ResponsiveContainer>
            <p className="footnote">
              Assumes current prices and no promotions. If you change prices or run a promotion, sales will differ
              from this forecast. The accuracy figures come from tests where the real prices were known.
              {grouped && " The range for a group of products or stores is based on how far past totals missed."}
            </p>
            <details>
              <summary>Show forecast as a table</summary>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Date</th><th>Low</th><th>Forecast</th><th>High</th>{adjusted && <th>Adjusted</th>}</tr></thead>
                  <tbody>
                    {data.forecast.map((f) => (
                      <tr key={f.date}><td>{shortDate(f.date)}</td><td>{count(f.p10)}</td><td className="strong">{count(f.p50)}</td><td>{count(f.p90)}</td>{adjusted && <td>{count(f.adjusted)}</td>}</tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <button onClick={() => downloadCsv("forecast.csv", data.forecast)}>
                <Icon name="download" size={16} /> Export CSV
              </button>
            </details>
          </section>

          <ReorderTable filters={filters} version={version} />

          <section className="card">
            <div className="card-header">
              <div>
                <h2>Accuracy over the last {run.metrics.test_days} days</h2>
                <p className="muted">Error is WAPE, so lower is better.</p>
              </div>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th rowSpan={2}>Days ahead</th>
                    <th className="group" colSpan={3}>Prices known</th>
                    <th className="group" colSpan={2}>Prices unknown</th>
                    <th className="group" colSpan={3}>Category totals</th>
                  </tr>
                  <tr>
                    <th className="divide">LightGBM</th><th>Ridge</th><th>Seasonal-naive</th>
                    <th className="divide">LightGBM</th><th>Ridge</th>
                    <th className="divide">LightGBM</th><th>Ridge</th><th>Seasonal-naive</th>
                  </tr>
                </thead>
                <tbody>
                  {run.metrics.horizons.map((h) => (
                    <tr key={h.horizon}>
                      <td className="strong">{h.horizon}</td>
                      <td className="divide">{percent(h.model_wape)}</td><td>{optional(h.ridge_wape)}</td><td>{percent(h.naive_wape)}</td>
                      <td className="divide">{optional(h.model_wape_unchanged)}</td><td>{optional(h.ridge_wape_unchanged)}</td>
                      <td className="divide">{percent(h.category_model_wape)}</td><td>{optional(h.category_ridge_wape)}</td><td>{percent(h.category_naive_wape)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="footnote">Each of the {run.metrics.folds} test periods was forecast by a model that had not seen it.</p>
          </section>
        </>
      )}
    </main>
  );
}
