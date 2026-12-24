from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import ForecastAdjustment, NewsArticle, Product
from ..services import auth, gemini, news

router = APIRouter(prefix="/api/news")
can_change = [Depends(auth.require(auth.PURCHASING))]


def _row(item):
    return {c.name: getattr(item, c.name) for c in item.__table__.columns}


@router.get("")
def read(session: Session = Depends(get_session)):
    articles = session.scalars(select(NewsArticle).order_by(NewsArticle.published_at.desc()).limit(100))
    adjustments = session.scalars(select(ForecastAdjustment).order_by(ForecastAdjustment.created_at.desc()))
    return {"articles": [_row(a) for a in articles], "adjustments": [_row(a) for a in adjustments]}


@router.post("/refresh", dependencies=can_change)
def refresh(session: Session = Depends(get_session)):
    try:
        return news.refresh(session)
    except (news.NewsError, gemini.AIError) as error:
        raise HTTPException(502, str(error))


class Adjustment(BaseModel):
    category: str
    percent: float = Field(ge=-90, le=200)
    note: str = Field(default="", max_length=300)
    article_id: int | None = None


@router.post("/adjustments", dependencies=can_change)
def add(adjustment: Adjustment, session: Session = Depends(get_session)):
    if not session.scalar(select(Product.product_id).where(Product.category == adjustment.category).limit(1)):
        raise HTTPException(422, "Unknown category.")
    session.add(ForecastAdjustment(**adjustment.model_dump(), created_at=datetime.now(timezone.utc)))
    session.commit()
    return {"ok": True}


@router.delete("/adjustments/{adjustment_id}", dependencies=can_change)
def remove(adjustment_id: int, session: Session = Depends(get_session)):
    found = session.get(ForecastAdjustment, adjustment_id)
    if found is None:
        raise HTTPException(404, "No such adjustment.")
    session.delete(found)
    session.commit()
    return {"ok": True}
