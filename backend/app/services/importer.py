"""Validate a sales CSV and load it, replacing whatever was there before."""

import csv
import io
import math
from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from ..models import Forecast, PriceRecommendation, Product, SalesRecord
from .forecast import STOPPED_AFTER

# "Unit Cost" is optional. Where it is missing, cost is assumed to be this share of price.
ASSUMED_COST_RATIO = 0.6
MAX_ERRORS = 20


def _number(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value < 0:
        raise ValueError("must be zero or more")
    return value


def _whole(text: str) -> int:
    value = _number(text)
    if not value.is_integer():
        raise ValueError("must be a whole number")
    return int(value)


def _price(text: str) -> float:
    value = _number(text)
    if value == 0:
        raise ValueError("must be above zero")
    return value


def _flag(text: str) -> bool:
    if text not in ("0", "1"):
        raise ValueError("must be 0 or 1")
    return text == "1"


def _text(text: str) -> str:
    if not text:
        raise ValueError("is empty")
    return text


# CSV column -> (database field, parser). "Demand Forecast" is deliberately not imported.
COLUMNS = {
    "Date": ("sale_date", date.fromisoformat),
    "Store ID": ("store_id", _text),
    "Product ID": ("product_id", _text),
    "Category": ("category", _text),
    "Region": ("region", _text),
    "Inventory Level": ("inventory_level", _whole),
    "Units Sold": ("units_sold", _whole),
    "Units Ordered": ("units_ordered", _whole),
    "Price": ("selling_price", _price),
    "Discount": ("discount", _number),
    "Competitor Pricing": ("competitor_price", _price),
    "Weather Condition": ("weather", _text),
    "Holiday/Promotion": ("is_promotional", _flag),
    "Seasonality": ("season", _text),
}


def _optional_price(text: str) -> float | None:
    return _price(text) if text else None


class CSVError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def parse(content: bytes) -> list[dict]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise CSVError(["The file is not UTF-8 text."])

    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise CSVError([f"Missing columns: {', '.join(missing)}"])

    has_cost = "Unit Cost" in reader.fieldnames
    rows, errors, seen = [], [], set()
    for line, raw in enumerate(reader, start=2):
        row = {}
        for column, (field, parser) in COLUMNS.items():
            try:
                row[field] = parser((raw[column] or "").strip())
            except ValueError as error:
                errors.append(f"Line {line}, {column}: {error}")
        complete = len(row) == len(COLUMNS)
        if has_cost:
            try:
                row["unit_cost"] = _optional_price((raw["Unit Cost"] or "").strip())
            except ValueError as error:
                errors.append(f"Line {line}, Unit Cost: {error}")
                complete = False
        if complete:
            key = (row["sale_date"], row["store_id"], row["product_id"])
            if key in seen:
                errors.append(f"Line {line}: repeats an earlier date, store and product")
            seen.add(key)
            rows.append(row)
        if len(errors) >= MAX_ERRORS:
            break

    if errors:
        raise CSVError(errors[:MAX_ERRORS])
    if not rows:
        raise CSVError(["The file has no data rows."])
    return rows


def load(session: Session, rows: list[dict]) -> dict:
    by_product = defaultdict(list)
    for row in rows:
        by_product[row["product_id"]].append(row)

    products, mixed, assumed, stopped = [], [], 0, 0
    cutoff = max(r["sale_date"] for r in rows) - timedelta(days=STOPPED_AFTER)
    for product_id, records in sorted(by_product.items()):
        categories = Counter(r["category"] for r in records)
        if len(categories) > 1:
            mixed.append(product_id)
        if not any(r["units_sold"] and r["sale_date"] > cutoff for r in records):
            stopped += 1
        # Each store's last row: a store may have none on the latest day.
        latest = list({r["store_id"]: r for r in sorted(records, key=lambda r: r["sale_date"])}.values())
        price = round(sum(r["selling_price"] for r in latest) / len(latest), 2)
        costs = [r["unit_cost"] for r in latest if r.get("unit_cost")]
        if not costs:
            assumed += 1
        cost = sum(costs) / len(costs) if costs else price * ASSUMED_COST_RATIO
        products.append({
            "product_id": product_id,
            "product_name": product_id,
            "category": categories.most_common(1)[0][0],
            "current_price": price,
            # Stock left after each store's last row.
            "current_stock": sum(max(0, r["inventory_level"] - r["units_sold"]) for r in latest),
            "unit_cost": round(cost, 2),
        })

    # Forecasts describe the old data, so they go too. The record of past training
    # runs and price decisions stays.
    session.execute(delete(PriceRecommendation))
    session.execute(delete(Forecast))
    session.execute(delete(SalesRecord))
    session.execute(delete(Product))
    session.execute(insert(Product), products)
    # unit_cost belongs to the product, not to each day's sales.
    session.execute(insert(SalesRecord), [{field: r[field] for field, _ in COLUMNS.values()} for r in rows])
    session.commit()

    warnings = []
    if mixed:
        warnings.append(
            f"{len(mixed)} {'product appears' if len(mixed) == 1 else 'products appear'} under more than one category. "
            "Category results for this file will not be reliable."
        )
    if stopped:
        subject, verdict, them = (
            ("product has", "It is", "it") if stopped == 1 else ("products have", "They are", "them")
        )
        warnings.append(
            f"{stopped} {subject} not sold in the last {STOPPED_AFTER} days of the data. "
            f"{verdict} treated as discontinued: no forecast, reorder or price for {them}."
        )
    if assumed:
        warnings.append(
            f"No unit cost for {assumed} of {len(products)} products, so it is assumed to be "
            f"{ASSUMED_COST_RATIO:.0%} of price. Price recommendations depend heavily on this. "
            'Add a "Unit Cost" column for real figures.'
        )
    return {"rows": len(rows), "products": len(products), "warnings": warnings}
