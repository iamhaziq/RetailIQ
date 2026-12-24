import pytest
from fastapi.testclient import TestClient

import generate
from app.main import app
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
    assert pricing.recommend(10, 6, 10, -2, demand=100, stock=500)["mode"] == "clearance"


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
