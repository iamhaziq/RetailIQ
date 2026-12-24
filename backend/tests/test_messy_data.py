from datetime import date, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db import Base
from app.models import Forecast
from app.services import forecast, importer

START, DAYS = date(2025, 1, 1), 200


def sales(rows):
    frame = pd.DataFrame(rows, columns=[
        "day", "store_id", "product_id", "units_sold", "inventory_level", "units_ordered",
    ])
    frame["sale_date"] = pd.Timestamp(START) + pd.to_timedelta(frame.pop("day"), unit="D")
    return frame.assign(
        category="Food", selling_price=10.0, discount=0.0, is_promotional=False, competitor_price=10.0,
    )


def units(rows, product):
    return forecast.prepare(sales(rows))["units_sold"][("S1", product)].to_numpy()


def test_missing_rows_and_sold_out_days():
    other = [(d, "S1", "B", 5, 50, 0) for d in range(10) if d != 8]  # store shut on day 8
    rows = other + [
        (0, "S1", "A", 3, 10, 0),
        (2, "S1", "A", 7, 7, 0),   # sold out, nothing on order
        (5, "S1", "A", 2, 9, 0),
        (9, "S1", "A", 1, 7, 0),
    ]
    expected = [3, 0, np.nan, np.nan, np.nan, 2, 0, 0, np.nan, 1]
    np.testing.assert_array_equal(units(rows, "A"), expected)


def test_reorder_keeps_unsold_items_and_drops_discontinued_ones():
    header = ",".join(importer.COLUMNS)
    lines = [header]
    for d in range(DAYS):
        for product in ["live", "out", "old"]:
            if (product == "old" and d > 100) or (product == "out" and d > DAYS - 4):
                continue
            left = product == "out" and d == DAYS - 4  # sells its last stock
            lines.append(
                f"{START + timedelta(d)},S1,{product},Food,N,{5 if left else 50},5,0,10,0,10,Sunny,0,Winter"
            )
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        result = importer.load(session, importer.parse("\n".join(lines).encode()))
        assert any("discontinued" in w for w in result["warnings"])
        forecast.run(session)
        assert set(session.scalars(select(Forecast.product_id))) == {"live", "out"}
        rows = {r["product_id"]: r for r in forecast.reorder(session, 5)}
        assert set(rows) == {"live", "out"}
        assert rows["out"]["available"] == 0 and rows["out"]["status"] == "Stockout risk"


def deliveries(delay, order=lambda d, rng: int(rng.integers(20, 60)) if d % 3 == 0 else 0, days=150, lost=0):
    """Stock movements for one item whose orders reach the shelf `delay` days later."""
    rng = np.random.default_rng(1)
    stock, orders, rows = 500, [], []
    for d in range(days):
        stock += max(0, orders[d - delay] - lost) if d >= delay and orders[d - delay] else 0
        sold = min(stock, int(rng.integers(8, 18)))
        orders.append(order(d, rng))
        rows.append((d, "S1", "A", sold, stock, orders[-1]))
        stock -= sold
    return sales(rows), orders


def waiting(frame, lead_time):
    return forecast.on_order(frame, lead_time)[("S1", "A")]


def test_orders_on_their_way_are_counted_once():
    for delay in [1, 5, 10]:
        frame, orders = deliveries(delay)
        for lead_time in [1, 5, 14]:  # the stock movements decide, not the chosen lead time
            assert waiting(frame, lead_time) == sum(orders[-delay:])
    frame, orders = deliveries(5, lost=1)  # deliveries one unit short
    assert waiting(frame, 14) == sum(orders[-5:])


def test_unclear_deliveries_use_the_lead_time():
    frame, orders = deliveries(5, order=lambda d, rng: 12)  # identical every day
    assert waiting(frame, 5) == 5 * 12
    frame, orders = deliveries(5, days=20)  # too short to tell
    assert waiting(frame, 3) == sum(orders[-3:])


def test_reorder_does_not_repeat_an_order_already_placed():
    # Orders arrive after 5 days; a large one was placed 2 days before the data ends.
    rng = np.random.default_rng(3)
    lines, stock, orders = [",".join(importer.COLUMNS)], 100, []
    for d in range(DAYS):
        stock += orders[d - 5] if d >= 5 else 0
        orders.append(300 if d == DAYS - 3 else 0 if d > DAYS - 12 else int(rng.integers(50, 90)) if d % 7 == 0 else 0)
        sold = min(stock, 10)
        lines.append(f"{START + timedelta(d)},S1,A,Food,N,{stock},{sold},{orders[-1]},10,0,10,Sunny,0,Winter")
        stock -= sold
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        importer.load(session, importer.parse("\n".join(lines).encode()))
        forecast.run(session)
        row = forecast.reorder(session, 5)[0]
    assert row["on_order"] == 300 and row["available"] == stock + 300
    assert row["status"] == "OK" and row["order_quantity"] == 0
