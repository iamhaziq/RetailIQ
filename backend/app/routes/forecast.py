from datetime import timedelta
from threading import Lock

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Forecast, Product, SalesRecord
from ..services import auth, forecast

router = APIRouter(prefix="/api/forecast")
_training = Lock()
HISTORY_DAYS = 60


@router.post("/run", dependencies=[Depends(auth.require(auth.INVENTORY))])
def run(session: Session = Depends(get_session)):
    if not _training.acquire(blocking=False):
        raise HTTPException(409, "A forecast is already being trained.")
    try:
        return forecast.run(session)
    except forecast.NotEnoughData as error:
        raise HTTPException(422, str(error))
    finally:
        _training.release()


@router.get("")
def read(
    category: str | None = None,
    product_id: str | None = None,
    store_id: str | None = None,
    horizon: int = Query(14),
    session: Session = Depends(get_session),
):
    if horizon not in forecast.HORIZONS:
        raise HTTPException(422, f"horizon must be one of {forecast.HORIZONS}")

    options = {
        "products": [
            {"product_id": p, "category": c}
            for p, c in session.execute(select(Product.product_id, Product.category).order_by(Product.product_id))
        ],
        "stores": list(session.scalars(select(SalesRecord.store_id).distinct().order_by(SalesRecord.store_id))),
    }
    latest = forecast.latest_run(session)
    if latest is None:
        return {"run": None, "options": options, "history": [], "forecast": []}

    def narrow(query, model):
        query = query.join(Product, Product.product_id == model.product_id)
        if category:
            query = query.where(Product.category == category)
        if product_id:
            query = query.where(model.product_id == product_id)
        if store_id:
            query = query.where(model.store_id == store_id)
        return query

    history = session.execute(narrow(
        select(SalesRecord.sale_date, func.sum(SalesRecord.units_sold))
        .where(SalesRecord.sale_date > latest.data_through - timedelta(days=HISTORY_DAYS)),
        SalesRecord,
    ).group_by(SalesRecord.sale_date).order_by(SalesRecord.sale_date)).all()

    ahead = session.execute(narrow(
        select(
            Forecast.forecast_date, func.count(), func.sum(Forecast.p10),
            func.sum(Forecast.p50), func.sum(Forecast.p90),
        ).where(Forecast.day_ahead <= horizon),
        Forecast,
    ).group_by(Forecast.forecast_date).order_by(Forecast.forecast_date)).all()

    # What the managers' adjustments add to each day, on top of the model.
    factors = forecast.adjustment_factors(session)
    extra = {}
    for day, group, units in session.execute(narrow(
        select(Forecast.forecast_date, Product.category, func.sum(Forecast.p50))
        .where(Forecast.day_ahead <= horizon),
        Forecast,
    ).group_by(Forecast.forecast_date, Product.category)):
        extra[day] = extra.get(day, 0) + units * (factors.get(group, 1) - 1)

    if product_id:
        level = "product"
    elif category and store_id:
        level = "category_store"
    else:
        level = "category" if category else "store" if store_id else "all"
    total = latest.metrics["ranges"][level]

    points, coverage = [], latest.metrics["coverage_80"]
    for day, series, p10, p50, p90 in ahead:
        if series > 1:  # ranges cannot simply be added across series
            p10, p90 = min(p50 * total["low"], p50), max(p50 * total["high"], p50)
            coverage = total["coverage"]
        points.append({
            "date": day, "p10": round(p10, 1), "p50": round(p50, 1), "p90": round(p90, 1),
            "adjusted": round(p50 + extra.get(day, 0), 1),
        })

    return {
        "run": {
            "generated_at": latest.generated_at,
            "data_through": latest.data_through,
            "metrics": latest.metrics,
        },
        "options": options,
        "history": [{"date": d, "actual": units} for d, units in history],
        "forecast": points,
        "coverage": coverage,
    }


@router.get("/reorder")
def reorder(
    category: str | None = None,
    product_id: str | None = None,
    store_id: str | None = None,
    lead_time: int = Query(5, ge=1, le=21),
    session: Session = Depends(get_session),
):
    return forecast.reorder(session, lead_time, category, product_id, store_id)
