"""LightGBM quantile forecasts per product and store, checked against seasonal-naive.

One model serves every day ahead. Each training row is "standing on day `origin`,
predict sales `ahead` days later", using only sales up to `origin` plus what a
retailer decides in advance (price, discount, promotion). Competitor price is the
last one seen. Weather is left out because it is not known in advance.
"""

import math
from datetime import datetime, timezone

import lightgbm as lgb
import numpy as np
import pandas as pd
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from ..models import Forecast, ForecastRun, PriceRecommendation, Product, SalesRecord

HORIZONS = (7, 14, 28)
MAX_AHEAD = max(HORIZONS)
QUANTILES = {"p10": 0.1, "p50": 0.5, "p90": 0.9}
FOLDS = 4
MIN_HISTORY = 120  # days needed before the first backtest window
SERIES = ["store_id", "product_id"]
CATEGORICAL = ["store", "product", "category", "weekday", "month"]
# The ways forecasts can be added up, each needing its own range.
LEVELS = {
    "all": [],
    "category": ["category"],
    "store": ["store"],
    "product": ["product"],
    "category_store": ["category", "store"],
}


class NotEnoughData(ValueError):
    pass


def load_sales(session: Session) -> pd.DataFrame:
    columns = [
        "sale_date", "store_id", "product_id", "category", "units_sold",
        "selling_price", "discount", "is_promotional", "competitor_price",
    ]
    query = select(*(getattr(SalesRecord, c) for c in columns))
    frame = pd.DataFrame(session.execute(query).all(), columns=columns)
    frame["sale_date"] = pd.to_datetime(frame["sale_date"])
    return frame


def prepare(sales: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """One wide table (days x series) per measure, with no gaps in the calendar."""
    days = pd.date_range(sales["sale_date"].min(), sales["sale_date"].max())
    wide = {
        name: sales.pivot(index="sale_date", columns=SERIES, values=name).reindex(days)
        for name in ["units_sold", "selling_price", "discount", "is_promotional", "competitor_price"]
    }
    for name in ["selling_price", "competitor_price"]:
        wide[name] = wide[name].astype(float).ffill()
    for name in ["units_sold", "discount", "is_promotional"]:
        wide[name] = wide[name].astype(float)

    units, price = wide["units_sold"], wide["selling_price"]
    wide["mean7"] = units.rolling(7, min_periods=1).mean()
    wide["mean28"] = units.rolling(28, min_periods=1).mean()
    wide["usual_price"] = price.rolling(56, min_periods=1).mean()
    # Average of this weekday over the last four weeks, ending on this day.
    wide["weekday4"] = sum(units.shift(7 * k) for k in range(4)) / 4
    return wide


def features(wide, info, origin: np.ndarray, series: np.ndarray, ahead: np.ndarray, plan: dict) -> pd.DataFrame:
    """`origin` and `series` are row and column positions; `plan` describes the target day."""
    units = wide["units_sold"].to_numpy()
    days = wide["units_sold"].index
    at_origin = lambda name: wide[name].to_numpy()[origin, series]
    target = days[0] + pd.to_timedelta(origin + ahead, unit="D")
    same_weekday = origin - 6 + (ahead - 1) % 7  # latest known day with the target's weekday
    usual = at_origin("usual_price")
    return pd.DataFrame({
        "store": info["store"][series],
        "product": info["product"][series],
        "category": info["category"][series],
        "weekday": target.weekday,
        "month": target.month,
        "year_sin": np.sin(2 * np.pi * target.dayofyear / 365.25),
        "year_cos": np.cos(2 * np.pi * target.dayofyear / 365.25),
        "ahead": ahead,
        "last": units[origin, series],
        "same_weekday": units[same_weekday, series],
        "weekday4": wide["weekday4"].to_numpy()[same_weekday, series],
        "mean7": at_origin("mean7"),
        "mean28": at_origin("mean28"),
        "price": plan["price"],
        "price_vs_usual": plan["price"] / usual,
        "competitor_vs_price": at_origin("competitor_price") / plan["price"],
        "discount": plan["discount"],
        "promo": plan["promo"],
    })


def series_info(sales: pd.DataFrame, columns: pd.MultiIndex) -> dict[str, np.ndarray]:
    stores = columns.get_level_values("store_id")
    products = columns.get_level_values("product_id")
    category = sales.groupby("product_id")["category"].agg(lambda s: s.mode().iat[0])
    code = lambda values: pd.factorize(values, sort=True)[0]
    return {
        "store": code(stores),
        "product": code(products),
        "category": code(category.loc[products]),
        "category_name": category.loc[products].to_numpy(),
    }


def actual_plan(wide, target: np.ndarray, series: np.ndarray) -> dict:
    return {
        "price": wide["selling_price"].to_numpy()[target, series],
        "discount": wide["discount"].to_numpy()[target, series],
        "promo": wide["is_promotional"].to_numpy()[target, series],
    }


def train(wide, info, last_day: int, rounds: int = 300) -> dict[str, lgb.Booster]:
    """Train on targets up to and including row `last_day`."""
    rng = np.random.default_rng(0)
    units = wide["units_sold"].to_numpy()
    target, series = np.nonzero(~np.isnan(units[: last_day + 1]))
    ahead = rng.integers(1, MAX_AHEAD + 1, size=len(target))
    origin = target - ahead
    keep = origin >= 27
    target, series, ahead, origin = target[keep], series[keep], ahead[keep], origin[keep]

    x = features(wide, info, origin, series, ahead, actual_plan(wide, target, series))
    data = lgb.Dataset(x, units[target, series], categorical_feature=CATEGORICAL, free_raw_data=False)
    base = {
        "objective": "quantile", "learning_rate": 0.03, "num_leaves": 31,
        "min_data_in_leaf": 100, "verbose": -1, "seed": 0, "deterministic": True,
    }
    return {name: lgb.train({**base, "alpha": q}, data, rounds) for name, q in QUANTILES.items()}


def predict(models, x: pd.DataFrame) -> dict[str, np.ndarray]:
    # Separate quantile models can cross; sorting puts them back in order.
    stacked = np.sort(np.clip(np.vstack([m.predict(x) for m in models.values()]), 0, None), axis=0)
    return dict(zip(models, stacked))


def window(wide, origin: int):
    """Positions for every series over the MAX_AHEAD days after `origin`."""
    n = wide["units_sold"].shape[1]
    ahead = np.repeat(np.arange(1, MAX_AHEAD + 1), n)
    series = np.tile(np.arange(n), MAX_AHEAD)
    return np.full(len(ahead), origin), series, ahead


def backtest(wide, info) -> pd.DataFrame:
    days = len(wide["units_sold"])
    folds = min(FOLDS, (days - MIN_HISTORY) // MAX_AHEAD)
    if folds < 2:
        raise NotEnoughData(f"Forecasting needs at least {MIN_HISTORY + 2 * MAX_AHEAD} days of sales.")

    units = wide["units_sold"].to_numpy()
    results = []
    for fold in range(folds):
        origin = days - 1 - (folds - fold) * MAX_AHEAD
        models = train(wide, info, origin)
        o, series, ahead = window(wide, origin)
        x = features(wide, info, o, series, ahead, actual_plan(wide, o + ahead, series))
        results.append(pd.DataFrame({
            "fold": fold,
            "ahead": ahead,
            "category": info["category_name"][series],
            "store": info["store"][series],
            "product": info["product"][series],
            "actual": units[o + ahead, series],
            "naive": x["same_weekday"],
            **predict(models, x),
        }))
    return pd.concat(results).dropna(subset=["actual", "naive", "p50"])


def wape(actual, predicted) -> float:
    return float(np.abs(actual - predicted).sum() / actual.sum())


def daily_totals(results: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    totals = results.groupby(["fold", "ahead", *by], as_index=False)[["actual", "naive", "p50"]].sum()
    totals["ratio"] = totals["actual"] / totals["p50"].clip(lower=1)
    return totals


def total_range(totals: pd.DataFrame) -> dict:
    """An 80% range for added-up forecasts, from how far past totals missed.

    Coverage is measured on a window that was not used to set the range.
    """
    covered = []
    for fold in totals["fold"].unique():
        others, this = totals[totals["fold"] != fold], totals[totals["fold"] == fold]
        low, high = others["ratio"].quantile([0.1, 0.9])
        covered.extend(this["ratio"].between(low, high))
    low, high = totals["ratio"].quantile([0.1, 0.9])
    return {"low": float(low), "high": float(high), "coverage": float(np.mean(covered))}


def evaluate(results: pd.DataFrame) -> dict:
    totals = daily_totals(results, LEVELS["category"])
    horizons = []
    for h in HORIZONS:
        part, total = results[results["ahead"] <= h], totals[totals["ahead"] <= h]
        horizons.append({
            "horizon": h,
            "model_wape": wape(part["actual"], part["p50"]),
            "naive_wape": wape(part["actual"], part["naive"]),
            "category_model_wape": wape(total["actual"], total["p50"]),
            "category_naive_wape": wape(total["actual"], total["naive"]),
        })
    return {
        "folds": int(results["fold"].nunique()),
        "test_days": int(results["fold"].nunique() * MAX_AHEAD),
        "horizons": horizons,
        "coverage_80": float(results["actual"].between(results["p10"], results["p90"]).mean()),
        "ranges": {name: total_range(daily_totals(results, by)) for name, by in LEVELS.items()},
    }


def run(session: Session) -> dict:
    """Backtest, retrain on everything, save the next MAX_AHEAD days."""
    sales = load_sales(session)
    if sales.empty:
        raise NotEnoughData("Import sales data first.")
    wide = prepare(sales)
    info = series_info(sales, wide["units_sold"].columns)
    metrics = evaluate(backtest(wide, info))

    last = len(wide["units_sold"]) - 1
    models = train(wide, info, last)
    origin, series, ahead = window(wide, last)
    # Future plan assumption: each price stays as it is, with no promotion.
    plan = {
        "price": wide["selling_price"].to_numpy()[origin, series],
        "discount": np.zeros(len(ahead)),
        "promo": np.zeros(len(ahead)),
    }
    predicted = predict(models, features(wide, info, origin, series, ahead, plan))

    end = wide["units_sold"].index[-1]
    columns = wide["units_sold"].columns
    rows = [
        {
            "store_id": columns[s][0],
            "product_id": columns[s][1],
            "day_ahead": int(a),
            "forecast_date": (end + pd.Timedelta(days=int(a))).date(),
            **{q: round(float(predicted[q][i]), 2) for q in QUANTILES},
        }
        for i, (s, a) in enumerate(zip(series, ahead))
    ]
    session.execute(delete(PriceRecommendation))
    session.execute(delete(Forecast))
    session.execute(insert(Forecast), rows)
    session.add(ForecastRun(
        generated_at=datetime.now(timezone.utc), data_through=end.date(), metrics=metrics,
    ))
    session.commit()
    return metrics


REVIEW_DAYS = 7  # how much demand one order should cover beyond the lead time


def reorder(session: Session, lead_time: int, category=None, product_id=None, store_id=None) -> list[dict]:
    """Stock on hand against forecast demand, for each product and store."""
    end = session.scalar(select(ForecastRun.data_through).order_by(ForecastRun.run_id.desc()).limit(1))
    if end is None:
        return []

    query = (
        select(
            SalesRecord.store_id, SalesRecord.product_id, Product.category,
            SalesRecord.inventory_level, SalesRecord.units_sold, SalesRecord.units_ordered,
        )
        .join(Product, Product.product_id == SalesRecord.product_id)
        .where(SalesRecord.sale_date == end)
    )
    for column, value in [
        (Product.category, category), (SalesRecord.product_id, product_id), (SalesRecord.store_id, store_id),
    ]:
        if value:
            query = query.where(column == value)

    ahead = {}
    for f in session.scalars(select(Forecast).order_by(Forecast.day_ahead)):
        ahead.setdefault((f.store_id, f.product_id), []).append((f.p50, f.p90))

    def need(days):
        """Expected demand, and demand with a safety buffer.

        The buffer treats each day's error as independent, so daily spreads
        combine as a root of squares and are not simply added.
        """
        expected = sum(p50 for p50, _ in days)
        buffer = sum((p90 - p50) ** 2 for p50, p90 in days) ** 0.5
        return expected, expected + buffer

    rows = []
    for store, product, group, inventory, sold, ordered in session.execute(query):
        days = ahead.get((store, product))
        if not days:
            continue
        # Stock left after the last day, plus what was ordered that day.
        available = max(0, inventory - sold) + ordered
        expected, reorder_point = need(days[:lead_time])
        target = need(days[: lead_time + REVIEW_DAYS])[1]
        if available < expected:
            status = "Stockout risk"
        elif available < reorder_point:
            status = "Order now"
        else:
            status = "OK"
        daily = sum(p50 for p50, _ in days) / len(days)
        rows.append({
            "store_id": store,
            "product_id": product,
            "category": group,
            "available": available,
            "lead_time_demand": round(expected),
            "reorder_point": math.ceil(reorder_point),
            "order_quantity": math.ceil(target - available) if status != "OK" else 0,
            "days_of_cover": round(available / daily, 1) if daily > 0 else None,
            "status": status,
        })
    order = ["Stockout risk", "Order now", "OK"]
    return sorted(rows, key=lambda r: (order.index(r["status"]), r["days_of_cover"] or math.inf))
