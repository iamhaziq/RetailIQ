from datetime import date, datetime

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Product(Base):
    __tablename__ = "products"

    product_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    product_name: Mapped[str] = mapped_column(String(255))
    category: Mapped[str] = mapped_column(String(100))
    current_price: Mapped[float]
    current_stock: Mapped[int]
    unit_cost: Mapped[float]


class SalesRecord(Base):
    __tablename__ = "sales_records"
    __table_args__ = (UniqueConstraint("sale_date", "store_id", "product_id"),)

    record_id: Mapped[int] = mapped_column(primary_key=True)
    sale_date: Mapped[date] = mapped_column(index=True)
    store_id: Mapped[str] = mapped_column(String(20))
    product_id: Mapped[str] = mapped_column(ForeignKey("products.product_id"), index=True)
    category: Mapped[str] = mapped_column(String(100))
    region: Mapped[str] = mapped_column(String(50))
    inventory_level: Mapped[int]
    units_sold: Mapped[int]
    units_ordered: Mapped[int]
    selling_price: Mapped[float]
    discount: Mapped[float]
    competitor_price: Mapped[float]
    weather: Mapped[str] = mapped_column(String(30))
    is_promotional: Mapped[bool]
    season: Mapped[str] = mapped_column(String(20))


class Forecast(Base):
    __tablename__ = "demand_forecasts"

    forecast_id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.product_id"), index=True)
    store_id: Mapped[str] = mapped_column(String(20))
    forecast_date: Mapped[date]
    day_ahead: Mapped[int]
    p10: Mapped[float]
    p50: Mapped[float]
    p90: Mapped[float]


class ForecastRun(Base):
    """One row per training run, kept as a history of model accuracy."""

    __tablename__ = "forecast_runs"

    run_id: Mapped[int] = mapped_column(primary_key=True)
    generated_at: Mapped[datetime]
    data_through: Mapped[date]
    metrics: Mapped[dict] = mapped_column(JSON)


class PriceRecommendation(Base):
    __tablename__ = "price_recommendations"

    rec_id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.product_id"))
    generated_at: Mapped[datetime]
    current_price: Mapped[float]
    competitor_price: Mapped[float]
    recommended_price: Mapped[float]
    elasticity: Mapped[float]
    mode: Mapped[str] = mapped_column(String(20))
    current_units: Mapped[float]
    new_units: Mapped[float]
    profit_gain: Mapped[float]
    revenue_gain: Mapped[float]
    note: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="pending")


class PriceDecision(Base):
    """Every accept, dismiss or undo, kept when prices are recalculated or data replaced."""

    __tablename__ = "price_decisions"

    decision_id: Mapped[int] = mapped_column(primary_key=True)
    decided_at: Mapped[datetime]
    username: Mapped[str] = mapped_column(String(100))
    product_id: Mapped[str] = mapped_column(String(20))  # no foreign key: products can be replaced
    current_price: Mapped[float]
    recommended_price: Mapped[float]
    status: Mapped[str] = mapped_column(String(20))


class NewsArticle(Base):
    __tablename__ = "news_articles"

    article_id: Mapped[int] = mapped_column(primary_key=True)
    headline: Mapped[str]
    summary: Mapped[str]
    source: Mapped[str | None]
    url: Mapped[str] = mapped_column(unique=True)
    published_at: Mapped[datetime | None]
    impact_level: Mapped[str] = mapped_column(String(10))
    related_category: Mapped[str] = mapped_column(String(100))
    ingested_at: Mapped[datetime]


class ForecastAdjustment(Base):
    """A manager's own judgement, shown beside the model forecast."""

    __tablename__ = "forecast_adjustments"

    adjustment_id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(100))
    percent: Mapped[float]
    note: Mapped[str] = mapped_column(String(300))
    article_id: Mapped[int | None] = mapped_column(ForeignKey("news_articles.article_id"))
    created_at: Mapped[datetime]


class AIRecommendation(Base):
    __tablename__ = "ai_recommendations"

    ai_rec_id: Mapped[int] = mapped_column(primary_key=True)
    generated_at: Mapped[datetime]
    recommendation_text: Mapped[str]
    model_used: Mapped[str] = mapped_column(String(100))
    prompt_hash: Mapped[str] = mapped_column(String(64))
    user_id: Mapped[int | None]


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime]
    last_login: Mapped[datetime | None]
