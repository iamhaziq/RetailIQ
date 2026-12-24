import pandas as pd
import pytest
from fastapi.testclient import TestClient

import generate
from app.db import SessionLocal
from app.main import app
from app.models import ForecastRun, SalesRecord
from app.services import agent, gemini, news, pricing


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    path = tmp_path_factory.mktemp("data") / "s.csv"
    generate.generate(path, days=300)
    with TestClient(app) as client:
        client.post("/api/import", files={"file": ("s.csv", path.read_bytes())})
        client.post("/api/forecast/run")
        yield client


def test_elasticity_recovers_the_known_values(client):
    client.post("/api/pricing/run")
    for row in client.get("/api/pricing").json()["elasticity"]:
        truth = generate.CATEGORIES[row["category"]][0]
        assert row["baseline"]["value"] == pytest.approx(truth, abs=0.2)
        assert row["promotion"]["value"] < row["baseline"]["value"]


def test_recommended_prices_respect_the_limits(client):
    assert client.post("/api/pricing/run").status_code == 200
    rows = client.get("/api/pricing").json()["recommendations"]
    assert len(rows) == 20
    for r in rows:
        change = r["recommended_price"] / r["current_price"] - 1
        assert abs(change) <= pricing.MAX_CHANGE + 0.001 or r["note"].startswith("Limits conflict")
    first = rows[0]["rec_id"]
    assert client.patch(f"/api/pricing/{first}", json={"status": "accepted"}).status_code == 200
    assert client.patch(f"/api/pricing/{first}", json={"status": "bought"}).status_code == 422


def test_price_rules():
    elastic = pricing.recommend(10, 6, 10, -4, demand=100, stock=50)
    inelastic = pricing.recommend(10, 6, 10, -0.5, demand=100, stock=50)
    assert elastic["recommended_price"] < 10 < inelastic["recommended_price"]
    assert elastic["recommended_price"] >= 6 / (1 - pricing.MARGIN_FLOOR) - 0.01
    assert pricing.recommend(10, 6, 10, -2, demand=100, stock=500, clearance=True)["mode"] == "clearance"


def test_surplus_is_judged_against_the_products_usual_stock():
    month = 14 * 10 / 30  # units sold in 14 days, when 10 units last 30 days
    assert not pricing.is_surplus(10, month, usual=30)  # a shop that always holds a month
    assert pricing.is_surplus(10, month, usual=12)      # the same stock, far above normal
    assert not pricing.is_surplus(10, 20, usual=2)      # will sell within the period anyway
    assert pricing.is_surplus(100, 5, usual=300)        # dead stock, even if it always was
    assert pricing.is_surplus(10, 0, usual=30) and not pricing.is_surplus(0, 0, usual=30)


def test_usual_cover_from_history():
    days = pd.date_range("2025-01-01", periods=100)
    sales = pd.DataFrame([
        {"sale_date": d.date(), "store_id": s, "product_id": "A", "inventory_level": 305, "units_sold": 5}
        for d in days for s in ["S1", "S2"]
    ])
    assert pricing.usual_cover(sales)["A"] == pytest.approx(60)


def test_news_refresh_and_adjustment(client, monkeypatch):
    monkeypatch.setattr(news, "search", lambda category: [{
        "headline": f"{category} shortage", "url": f"https://example.com/{category}",
        "related_category": category, "source": "Test", "published": "2026-01-01T00:00:00Z",
    }])
    monkeypatch.setattr(news, "classify", lambda items: (
        [{"id": i, "impact": "High", "summary": "x"} for i in range(len(items))] + [{"id": 99, "impact": "High"}], "m"))
    assert client.post("/api/news/refresh").json() == {"added": 5}
    assert client.post("/api/news/refresh").json() == {"added": 0}

    assert client.post("/api/news/adjustments", json={"category": "Toys", "percent": 10}).status_code == 200
    assert client.post("/api/news/adjustments", json={"category": "Nope", "percent": 10}).status_code == 422
    added = client.get("/api/news").json()["adjustments"][0]
    assert client.delete(f"/api/news/adjustments/{added['adjustment_id']}").status_code == 200


def test_assistant_uses_tools(client, monkeypatch):
    replies = [
        {"role": "model", "parts": [{"functionCall": {"name": "get_reorder", "args": {"lead_time": 7}}}]},
        {"role": "model", "parts": [{"text": "Order toys."}]},
    ]
    sent = []
    monkeypatch.setattr(gemini, "generate", lambda model, body: (sent.append(len(body["contents"])), replies.pop(0))[1])
    body = client.post("/api/assistant", json={"question": "What should I order?"}).json()
    assert body["answer"] == "Order toys." and body["sources"] == ["get_reorder"]
    assert sent == [1, 3]


def test_every_tool_runs(client):
    from app.db import SessionLocal

    with SessionLocal() as session:
        for name in agent.FUNCTIONS:
            assert "error" not in agent.call(session, name, {})
        assert "error" in agent.call(session, "get_news", {"nonsense": 1})
        assert "error" in agent.call(session, "delete_everything", {})


def test_adjustments_change_the_numbers(client):
    def read():
        points = client.get("/api/forecast", params={"category": "Toys"}).json()["forecast"]
        rows = client.get("/api/forecast/reorder", params={"category": "Toys"}).json()
        return sum(p["p50"] for p in points), sum(p["adjusted"] for p in points), rows

    model, adjusted, before = read()
    assert adjusted == pytest.approx(model, abs=1)
    client.post("/api/news/adjustments", json={"category": "Toys", "percent": 50})
    _, adjusted, after = read()
    assert adjusted == pytest.approx(model * 1.5, abs=2)
    assert sum(r["lead_time_demand"] for r in after) > sum(r["lead_time_demand"] for r in before)
    assert after[0]["adjustment_percent"] == 50
    with SessionLocal() as session:
        told = agent.call(session, "get_forecast", {"category": "Toys"})
    assert told["expected_units"]["Toys"] > told["model_units_before_manager_adjustments"]["Toys"]

    for row in client.get("/api/news").json()["adjustments"]:
        client.delete(f"/api/news/adjustments/{row['adjustment_id']}")


def test_decisions_and_runs_are_kept(client):
    client.post("/api/pricing/run")
    first = client.get("/api/pricing").json()["recommendations"][0]
    client.patch(f"/api/pricing/{first['rec_id']}", json={"status": "accepted"})

    client.post("/api/pricing/run")
    again = {r["product_id"]: r for r in client.get("/api/pricing").json()["recommendations"]}
    assert again[first["product_id"]]["status"] == "accepted"

    # The inventory manager retraining must not undo the purchasing manager's decision.
    client.post("/api/forecast/run")
    client.post("/api/pricing/run")
    again = {r["product_id"]: r for r in client.get("/api/pricing").json()["recommendations"]}
    assert again[first["product_id"]]["status"] == "accepted"

    with SessionLocal() as session:
        runs = session.query(ForecastRun).count()
        data = session.query(SalesRecord).count()
    assert data and runs

    # Replacing the data clears the forecast but not the records.
    lines = ["Date,Store ID,Product ID,Category,Region,Inventory Level,Units Sold,Units Ordered,"
             "Price,Discount,Competitor Pricing,Weather Condition,Holiday/Promotion,Seasonality",
             "2022-01-01,S001,P0001,Toys,North,10,5,0,10,0,10,Sunny,0,Winter"]
    result = client.post("/api/import", files={"file": ("k.csv", "\n".join(lines).encode())}).json()
    assert "assumed" in result["warnings"][0]
    assert client.get("/api/products").json()[0]["unit_cost"] == 6
    assert client.get("/api/forecast").json()["run"] is None
    assert client.get("/api/forecast/reorder").json() == []
    assert client.get("/api/pricing").json()["decisions"][0]["status"] == "accepted"
    with SessionLocal() as session:
        assert session.query(ForecastRun).count() == runs
