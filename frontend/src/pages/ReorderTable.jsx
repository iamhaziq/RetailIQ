import { useEffect, useState } from "react";
import { getReorder } from "../api.js";
import { downloadCsv } from "../csv.js";

const SHOWN = 10;
const MARK = { "Stockout risk": "▲", "Order now": "●", OK: "✓" };

export default function ReorderTable({ filters, version }) {
  const [leadTime, setLeadTime] = useState("5");
  const [rows, setRows] = useState([]);
  const [showAll, setShowAll] = useState(false);
  const [error, setError] = useState("");
  const { category, product_id, store_id } = filters;

  useEffect(() => {
    let current = true;
    getReorder({ category, product_id, store_id }, leadTime)
      .then((body) => current && (setRows(body), setError("")))
      .catch((e) => current && (setRows([]), setError(e.message)));
    return () => { current = false; };
  }, [category, product_id, store_id, leadTime, version]);

  const atRisk = rows.filter((r) => r.status === "Stockout risk").length;
  const toOrder = rows.filter((r) => r.status === "Order now").length;

  return (
    <section className="card">
      <div className="bar">
        <h2>Reorder suggestions</h2>
        <label>
          Supplier lead time
          <select value={leadTime} onChange={(e) => setLeadTime(e.target.value)}>
            {[1, 3, 5, 7, 14, 21].map((d) => (
              <option key={d} value={d}>{d} {d === 1 ? "day" : "days"}</option>
            ))}
          </select>
        </label>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <p role="status">
        {atRisk || toOrder ? (
          <>
            <span className="risk">▲ {atRisk} may run out</span> before a new order arrives, and{" "}
            <span className="soon">● {toOrder} should be ordered now</span>.
          </>
        ) : (
          "✓ Nothing needs ordering."
        )}
      </p>
      <table>
        <thead>
          <tr>
            <th>Product</th><th>Store</th><th>Status</th><th>Stock</th><th>Days of cover</th>
            <th>Reorder point</th><th>Order quantity</th>
          </tr>
        </thead>
        <tbody>
          {(showAll ? rows : rows.slice(0, SHOWN)).map((r) => (
            <tr key={`${r.store_id}-${r.product_id}`}>
              <td>{r.product_id} <span className="muted">{r.category}</span></td>
              <td>{r.store_id}</td>
              <td className={r.status === "Stockout risk" ? "risk" : r.status === "Order now" ? "soon" : ""}>
                {MARK[r.status]} {r.status}
              </td>
              <td>{r.available}</td>
              <td>{r.days_of_cover ?? "–"}</td>
              <td>{r.reorder_point}</td>
              <td>{r.order_quantity || "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="bar">
        {rows.length > SHOWN && (
          <button onClick={() => setShowAll((v) => !v)}>{showAll ? "Show fewer" : `Show all ${rows.length}`}</button>
        )}
        <button onClick={() => downloadCsv("reorder.csv", rows)} disabled={!rows.length}>Export CSV</button>
      </div>
      <p className="muted">
        Stock includes orders placed on the last day of data. Each order covers the lead time plus 7 days,
        with a safety buffer.
      </p>
    </section>
  );
}
