from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import PriceRecommendation, Product
from ..services import auth, pricing

router = APIRouter(prefix="/api/pricing")
can_change = [Depends(auth.require(auth.PURCHASING))]


@router.get("")
def read(session: Session = Depends(get_session)):
    rows = session.execute(
        select(PriceRecommendation, Product.category)
        .join(Product, Product.product_id == PriceRecommendation.product_id)
        .order_by(PriceRecommendation.profit_gain.desc())
    ).all()
    sales = pricing.load(session)
    return {
        "elasticity": pricing.estimate(sales) if not sales.empty else [],
        "recommendations": [
            {"category": category, **{c.name: getattr(r, c.name) for c in r.__table__.columns}}
            for r, category in rows
        ],
        "rules": {
            "margin_floor": pricing.MARGIN_FLOOR, "max_change": pricing.MAX_CHANGE,
            "competitor_band": pricing.COMPETITOR_BAND, "days": pricing.HORIZON,
        },
    }


@router.post("/run", dependencies=can_change)
def run(session: Session = Depends(get_session)):
    try:
        pricing.run(session)
    except pricing.PricingError as error:
        raise HTTPException(422, str(error))
    return {"ok": True}


class Decision(BaseModel):
    status: Literal["accepted", "dismissed", "pending"]


@router.patch("/{rec_id}", dependencies=can_change)
def decide(rec_id: int, decision: Decision, session: Session = Depends(get_session)):
    found = session.get(PriceRecommendation, rec_id)
    if found is None:
        raise HTTPException(404, "No such recommendation.")
    found.status = decision.status
    session.commit()
    return {"ok": True}
