import numpy as np
import pytest
from fastapi.testclient import TestClient

import generate
from app.main import app
from app.services import forecast


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    path = tmp_path_factory.mktemp("data") / "short.csv"
    generate.generate(path, days=200)
    with TestClient(app) as client:
        client.post("/api/import", files={"file": ("s.csv", path.read_bytes())})
        yield client


def test_train_then_read(client):
    assert client.get("/api/forecast").json()["run"] is None

    metrics = client.post("/api/forecast/run").json()
    assert [h["horizon"] for h in metrics["horizons"]] == [7, 14, 28]
    for h in metrics["horizons"]:
        assert h["model_wape"] < h["naive_wape"]
        assert h["ridge_wape"] < h["naive_wape"]
        assert h["model_wape"] < h["model_wape_unchanged"]  # not knowing prices costs accuracy

    for params in [{}, {"category": "Toys"}, {"product_id": "P0001", "store_id": "S001"}]:
        body = client.get("/api/forecast", params={"horizon": 7, **params}).json()
        assert len(body["forecast"]) == 7 and len(body["history"]) == 60
        assert all(p["p10"] <= p["p50"] <= p["p90"] for p in body["forecast"])
    assert client.get("/api/forecast", params={"horizon": 30}).status_code == 422


def test_model_cannot_see_the_future(client):
    """Changing sales after the origin must not change the features built at it."""
    from app.db import SessionLocal

    with SessionLocal() as session:
        sales = forecast.load_sales(session)
    origin = 150

    def build(frame):
        wide = forecast.prepare(frame)
        info = forecast.series_info(frame, wide["units_sold"].columns)
        o, series, ahead = forecast.window(wide, origin)
        plan = forecast.actual_plan(wide, o + ahead, series)
        return forecast.features(wide, info, o, series, ahead, plan)

    changed = sales.copy()
    later = changed["sale_date"] > sales["sale_date"].min() + np.timedelta64(origin, "D")
    changed.loc[later, ["units_sold", "competitor_price"]] = 999
    assert build(sales).equals(build(changed))


def test_reorder_suggestions(client):
    client.post("/api/forecast/run")
    rows = client.get("/api/forecast/reorder", params={"lead_time": 7}).json()
    assert len(rows) == 100
    for r in rows:
        assert r["reorder_point"] >= r["lead_time_demand"]
        if r["status"] == "OK":
            assert r["available"] >= r["lead_time_demand"] and r["order_quantity"] == 0
        else:
            assert r["available"] < r["reorder_point"] and r["order_quantity"] > 0

    one = client.get("/api/forecast/reorder", params={"product_id": "P0001", "store_id": "S001"}).json()
    assert len(one) == 1
    short = client.get("/api/forecast/reorder", params={"lead_time": 1}).json()
    assert sum(r["status"] != "OK" for r in short) <= sum(r["status"] != "OK" for r in rows)
    assert client.get("/api/forecast/reorder", params={"lead_time": 22}).status_code == 422
