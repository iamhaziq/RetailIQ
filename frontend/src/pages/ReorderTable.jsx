import { useEffect, useState } from "react";
import { getReorder } from "../api.js";
import { downloadCsv } from "../csv.js";
import { ErrorAlert, Icon } from "../ui.jsx";

const SHOWN = 10;
const TONE = { "Stockout risk": "risk", "Order now": "soon", OK: "good" };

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
      <div className="card-header">
        <div>
          <h2>Reorder suggestions</h2>
          <p className="muted" role="status">
            {atRisk || toOrder
              ? `${atRisk} may run out before a new order arrives, and ${toOrder} should be ordered now.`
              : "Nothing needs ordering."}
          </p>
        </div>
        <div className="filters">
          <label>
            Supplier lead time
            <select value={leadTime} onChange={(e) => setLeadTime(e.target.value)}>
              {[1, 3, 5, 7, 14, 21].map((d) => (
                <option key={d} value={d}>{d} {d === 1 ? "day" : "days"}</option>
              ))}
            </select>
          </label>
          <button onClick={() => downloadCsv("reorder.csv", rows)} disabled={!rows.length}>
            <Icon name="download" size={16} /> Export CSV
          </button>
        </div>
      </div>
      <ErrorAlert>{error}</ErrorAlert>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Product</th><th className="left">Store</th><th className="left">Status</th><th>Stock</th><th>On order</th><th>Days of cover</th>
              <th>Reorder point</th><th>Order quantity</th>
            </tr>
          </thead>
          <tbody>
            {(showAll ? rows : rows.slice(0, SHOWN)).map((r) => (
              <tr key={`${r.store_id}-${r.product_id}`}>
                <td className="strong">{r.product_id}<span className="sub">{r.category}</span></td>
                <td className="left">{r.store_id}</td>
                <td className="left"><span className={`badge ${TONE[r.status]}`}>{r.status}</span></td>
                <td>{r.available - r.on_order}</td>
                <td>{r.on_order || "–"}</td>
                <td>{r.days_of_cover ?? "–"}</td>
                <td>{r.reorder_point}</td>
                <td className="strong">{r.order_quantity || "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > SHOWN && (
        <button className="ghost small" onClick={() => setShowAll((v) => !v)}>{showAll ? "Show fewer" : `Show all ${rows.length}`}</button>
      )}
      <p className="footnote">
        On order is what has been ordered but has not reached stock yet, worked out from your stock movements.
        It counts towards days of cover. Each order covers the lead time plus 7 days, with a safety buffer.
      </p>
    </section>
  );
}
