import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import generate
from app.db import SessionLocal
from app.main import app
from app.models import ForecastRun, PriceRecommendation, SalesRecord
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

    # An answer without words is not an answer: the next model is tried.
    replies = [{"role": "model", "parts": [{"text": t}]} for t in [".", "Order toys."]]
    assert client.post("/api/assistant", json={"question": "What should I order?"}).json()["answer"] == "Order toys."


def test_assistant_must_answer_on_its_last_step(client, monkeypatch):
    modes = []

    def generate(model, body):
        modes.append(body["toolConfig"]["functionCallingConfig"]["mode"])
        if modes[-1] == "NONE":
            return {"role": "model", "parts": [{"text": "Garden chairs are not in the data."}]}
        return {"role": "model", "parts": [{"functionCall": {"name": "get_reorder", "args": {"product": "chairs"}}}]}

    monkeypatch.setattr(gemini, "generate", generate)
    reply = client.post("/api/assistant", json={"question": "Do I need to reorder garden chairs?"})
    assert reply.status_code == 200 and "not in the data" in reply.json()["answer"]
    assert modes == ["AUTO"] * (agent.MAX_STEPS - 1) + ["NONE"]


def test_every_tool_runs(client, monkeypatch):
    client.post("/api/pricing/run")
    with SessionLocal() as session:
        for name in agent.FUNCTIONS:
            assert "error" not in agent.call(session, name, {})
        assert "error" in agent.call(session, "get_news", {"nonsense": 1})
        assert "error" in agent.call(session, "delete_everything", {})

        # The accuracy measured is for everything, and must say so when asked about one category.
        assert "all products" in agent.call(session, "get_forecast", {"category": "Toys"})["model_error"]["covers"]

        # Clearance rarely pays, so it must be listed even when it is last by profit.
        rows = session.scalars(select(PriceRecommendation).order_by(PriceRecommendation.profit_gain)).all()
        for r in rows:
            r.mode = "profit"
        rows[0].mode = "clearance"
        told = agent.call(session, "get_pricing", {})
        assert [r["product_id"] for r in told["clearance"]] == [rows[0].product_id]
        assert told["products_priced"] == len(rows) and told["on_clearance"] == 1
        for r in told["recommendations"] + told["clearance"]:
            change = r["recommended_price"] - r["current_price"]
            assert r["change"] == ("rise" if change > 0 else "cut" if change < 0 else "keep")

        # Every price is listed, and if the list is cut short the rest are counted.
        assert len(told["recommendations"]) == len(rows) and told["not_listed"] == 0
        assert sum(r["change"] == "cut" for r in told["recommendations"]) == told["price_cuts"]
        monkeypatch.setattr(agent, "LISTED", 3)
        short = agent.call(session, "get_pricing", {})
        assert len(short["recommendations"]) == 3 and short["not_listed"] == len(rows) - 3
        session.rollback()


def test_assistant_finds_names_as_people_write_them():
    known = ["Smart Watch", "Whole Milk 2L", "Winter Parka", "Winter Boots", "P001", "P0010"]
    for wanted, name in [
        ("smart watches", "Smart Watch"), ("Winter Parkas", "Winter Parka"), ("milk", "Whole Milk 2L"),
        ("P001", "P001"),
    ]:
        assert agent._find("product", wanted, known) == name
    for wanted in ["winter", "P00", "sofa", "", "s"]:  # unclear, partial code, unknown, empty
        with pytest.raises(agent.NotFound):
            agent._find("product", wanted, known)


def test_assistant_never_reads_a_wrong_name_as_nothing_to_do(client):
    with SessionLocal() as session:
        def ask(tool, **args):
            return agent.call(session, tool, args)

        for tool in ["get_forecast", "get_reorder", "get_pricing", "get_news"]:
            assert "P0002" in ask(tool, category="p0002")["error"]  # told it is a product
            assert "Toys" in ask(tool, category="Sofas")["error"]   # told what exists
        assert ask("get_reorder", category="toys") == ask("get_reorder", category="Toys")
        assert "error" in ask("get_reorder", product="Sofa")
        assert "error" in ask("get_reorder", store="Nowhere")

        one = ask("get_reorder", product="p0002", lead_time=5)
        rows = client.get("/api/forecast/reorder", params={"product_id": "P0002", "lead_time": 5}).json()
        assert [r["order_quantity"] for r in one["stock_by_store"]] == [r["order_quantity"] for r in rows]
        assert len(ask("get_reorder", product="P0002", store="S001")["stock_by_store"]) == 1

        shown = client.get("/api/forecast", params={"product_id": "P0002", "store_id": "S001"}).json()["forecast"]
        told = ask("get_forecast", product="P0002", store="S001")["expected_units"]["P0002"]
        assert told == pytest.approx(sum(p["p50"] for p in shown), abs=2)


def test_clearance_never_raises_a_price():
    for elasticity in [-0.3, -0.8, -1.5, -3]:
        for cost in [4, 9, 9.9, 12]:
            for competitor in [5, 10, 20]:
                r = pricing.recommend(10, cost, competitor, elasticity, demand=100, stock=900, clearance=True)
                assert r["recommended_price"] <= 10 and r["note"]
    assert pricing.recommend(10, 5, 10, -2, demand=100, stock=900, clearance=True)["recommended_price"] < 10


def test_a_price_effect_must_be_clear():
    def sales(elasticity):
        rng = np.random.default_rng(1)
        days = pd.date_range("2025-01-01", periods=300)
        prices = rng.uniform(8, 12, len(days))
        return pd.DataFrame({
            "sale_date": days.date, "store_id": "S1", "product_id": "A", "category": "Toys",
            "units_sold": np.round(100 * (prices / 10) ** elasticity * rng.lognormal(0, 0.3, len(days))),
            "inventory_level": 10_000, "selling_price": prices, "discount": 0.0, "is_promotional": False,
            "weather": "Sunny", "season": "Winter",
        })

    assert not pricing.estimate(sales(0))[0]["clear"]
    assert pricing.estimate(sales(-2))[0]["clear"]


def test_no_prices_without_a_clear_effect(client, monkeypatch):
    unclear = [{"category": "Toys", "baseline": {"value": -0.01}, "clear": False}]
    monkeypatch.setattr(pricing, "estimate", lambda sales: unclear)
    reply = client.post("/api/pricing/run")
    assert reply.status_code == 422 and "no clear effect" in reply.json()["detail"]


def test_price_cut_warns_when_stock_is_short(client):
    client.post("/api/pricing/run")
    supply = {}
    for r in client.get("/api/forecast/reorder", params={"lead_time": pricing.LEAD_TIME}).json():
        supply[r["product_id"]] = supply.get(r["product_id"], 0) + r["available"]
    warned = 0
    for r in client.get("/api/pricing").json()["recommendations"]:
        short = r["recommended_price"] < r["current_price"] and r["new_units"] - supply[r["product_id"]] >= 1
        assert short == r["note"].startswith("Order stock before cutting")
        warned += short
    assert warned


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
