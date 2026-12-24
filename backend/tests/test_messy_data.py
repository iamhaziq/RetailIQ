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
