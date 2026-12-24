"""Price elasticity by category, and recommended prices within guardrails."""

from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from ..models import Forecast, PriceDecision, PriceRecommendation, Product, SalesRecord
from . import forecast

MARGIN_FLOOR = 0.25      # keep at least this share of the price as profit
MAX_CHANGE = 0.20        # never move a price further than this in one step
COMPETITOR_BAND = 0.15   # stay this close to the competitor's price
CLEARANCE_COVER = 1.2    # stock above this multiple of forecast demand is surplus
HORIZON = 14


class PricingError(ValueError):
    pass


def load(session: Session) -> pd.DataFrame:
    columns = [
        "sale_date", "store_id", "product_id", "category", "units_sold", "inventory_level",
        "selling_price", "discount", "is_promotional", "competitor_price", "weather", "season",
    ]
    query = select(*(getattr(SalesRecord, c) for c in columns))
    return pd.DataFrame(session.execute(query).all(), columns=columns)


def estimate(sales: pd.DataFrame) -> list[dict]:
    """Log-log regression per category with one intercept per store and product.

    Days with no sales or sold out are left out: what people wanted is unknown.
    """
    data = sales[(sales["units_sold"] > 0) & (sales["units_sold"] < sales["inventory_level"])].copy()
    paid = data["selling_price"] * (1 - data["discount"].clip(upper=99) / 100)
    data["log_units"] = np.log(data["units_sold"])
    data["log_price"] = np.log(paid)
    data["promo"] = data["is_promotional"].astype(float)

    results = []
    for category, part in data.groupby("category"):
        series = [part["store_id"], part["product_id"]]
        centred_price = part["log_price"] - part.groupby(series)["log_price"].transform("mean")
        x = pd.concat([
            part["log_price"].rename("price"),
            (centred_price * part["promo"]).rename("price_promo"),
            part["promo"],
            pd.get_dummies(part[["weather", "season"]], drop_first=True, dtype=float),
            pd.get_dummies(pd.to_datetime(part["sale_date"]).dt.weekday, prefix="day", drop_first=True, dtype=float),
        ], axis=1)
        x = x - x.groupby(series).transform("mean")
        y = part["log_units"] - part.groupby(series)["log_units"].transform("mean")
        x = x.loc[:, x.std() > 1e-9]
        if "price" not in x or len(x) < x.shape[1] + 50 or x["price"].std() < 0.01:
            continue  # prices hardly ever changed, so there is nothing to learn from

        matrix, target = x.to_numpy(), y.to_numpy()
        beta, *_ = np.linalg.lstsq(matrix, target, rcond=None)
        residual = target - matrix @ beta
        inverse = np.linalg.pinv(matrix.T @ matrix)
        dof = len(target) - matrix.shape[1] - part.groupby(series).ngroups
        if dof <= 0:
            continue
        # Robust (HC1) standard errors.
        covariance = inverse @ (matrix.T * residual**2) @ matrix @ inverse * len(target) / dof
        names = list(x.columns)

        def summary(*terms):
            pick = np.array([name in terms for name in names], dtype=float)
            value, se = float(pick @ beta), float(np.sqrt(pick @ covariance @ pick))
            return {"value": value, "se": se, "low": value - 1.96 * se, "high": value + 1.96 * se}

        results.append({
            "category": category,
            "baseline": summary("price"),
            "promotion": summary("price", "price_promo") if "price_promo" in names else None,
            "r_squared": float(1 - (residual**2).sum() / (target**2).sum()),
            "observations": len(target),
        })
    return results


def recommend(price, cost, competitor, elasticity, demand, stock) -> dict:
    """Try every price in the allowed range and keep the best one.

    Demand follows the fitted curve: demand * (new price / price) ** elasticity.
    """
    clearance = stock > demand * CLEARANCE_COVER
    floor = cost * 1.05 if clearance else cost / (1 - MARGIN_FLOOR)
    low = max(floor, price * (1 - MAX_CHANGE), competitor * (1 - COMPETITOR_BAND))
    high = min(price * (1 + MAX_CHANGE), competitor * (1 + COMPETITOR_BAND))
    note = ""
    if low > high:
        # The limits contradict each other. Never go below the margin floor.
        low = high = max(floor, high)
        note = "Limits conflict; price set by the margin floor or competitor ceiling."

    candidates = np.linspace(low, high, 200)
    units = demand * (candidates / price) ** elasticity
    if clearance:
        score = candidates * np.minimum(units, stock)  # most cash from surplus stock
    else:
        score = (candidates - cost) * units
    best = int(np.argmax(score))
    new_price, new_units = float(candidates[best]), float(units[best])

    if not note and high > low and best in (0, len(candidates) - 1):
        note = "Best price is at a limit."
    return {
        "recommended_price": round(new_price, 2),
        "mode": "clearance" if clearance else "profit",
        "current_units": demand,
        "new_units": new_units,
        "profit_gain": (new_price - cost) * new_units - (price - cost) * demand,
        "revenue_gain": new_price * new_units - price * demand,
        "note": note,
    }


def run(session: Session) -> None:
    sales = load(session)
    if sales.empty:
        raise PricingError("Import sales data first.")
    demand = {}
    for product, p50 in session.execute(
        select(Forecast.product_id, Forecast.p50).where(Forecast.day_ahead <= HORIZON)
    ):
        demand[product] = demand.get(product, 0) + p50
    if not demand:
        raise PricingError("Train the forecast first: prices are based on forecast demand.")

    elasticity = {r["category"]: r["baseline"]["value"] for r in estimate(sales)}
    latest = sales.sort_values("sale_date").groupby(["store_id", "product_id"]).tail(1)
    competitor = latest.groupby("product_id")["competitor_price"].mean()

    rows, now = [], datetime.now(timezone.utc)
    factors = forecast.adjustment_factors(session)
    # A decision still stands if the same change is recommended again. It is read from
    # the history, since retraining the forecast clears the recommendations.
    decided = {
        (d.product_id, d.current_price, d.recommended_price): d.status
        for d in session.scalars(select(PriceDecision).order_by(PriceDecision.decision_id))
    }
    for p in session.scalars(select(Product)):
        e = elasticity.get(p.category)
        # A positive or missing elasticity gives no sensible basis for a price.
        if e is None or e >= 0 or p.product_id not in demand or p.product_id not in competitor:
            continue
        result = recommend(
            p.current_price, p.unit_cost, float(competitor[p.product_id]), e,
            demand[p.product_id] * factors.get(p.category, 1), p.current_stock,
        )
        rows.append({
            "product_id": p.product_id, "generated_at": now, "current_price": p.current_price,
            "competitor_price": round(float(competitor[p.product_id]), 2), "elasticity": e,
            "status": decided.get((p.product_id, p.current_price, result["recommended_price"]), "pending"),
            **result,
        })
    if not rows:
        raise PricingError("Prices have not varied enough to estimate how demand responds to them.")
    session.execute(delete(PriceRecommendation))
    session.execute(insert(PriceRecommendation), rows)
    session.commit()
