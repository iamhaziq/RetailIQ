"""Generate synthetic retail data with a KNOWN price effect.

Same columns as the Kaggle "Retail Store Inventory Forecasting" CSV. Because the
true elasticities are set here, the app's estimates can be checked against them.
It shows the software works; it says nothing about accuracy on real shops.
"""

import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

# category -> (baseline elasticity, base price range, average daily units)
CATEGORIES = {
    "Groceries": (-1.4, (3, 12), 90),
    "Toys": (-2.2, (10, 40), 45),
    "Electronics": (-2.5, (30, 120), 30),
    "Furniture": (-1.8, (60, 200), 20),
    "Clothing": (-2.0, (15, 60), 60),
}
PROMO_EXTRA = -0.5  # demand is this much more price-sensitive during a promotion
STORES = [("S001", "North"), ("S002", "South"), ("S003", "East"), ("S004", "West"), ("S005", "North")]
WEATHER = {"Sunny": 1.05, "Cloudy": 1.0, "Rainy": 0.92, "Snowy": 0.85}
WEEKDAY = [0.90, 0.88, 0.92, 0.97, 1.10, 1.25, 1.15]  # Monday first
COLUMNS = [
    "Date", "Store ID", "Product ID", "Category", "Region", "Inventory Level",
    "Units Sold", "Units Ordered", "Demand Forecast", "Price", "Discount",
    "Weather Condition", "Holiday/Promotion", "Competitor Pricing", "Seasonality", "Unit Cost",
]


def season(day: date) -> str:
    return ["Winter", "Spring", "Summer", "Autumn"][(day.month % 12) // 3]


def generate(path: Path, days: int = 731, seed: int = 42) -> int:
    rng = random.Random(seed)
    products = []
    for i in range(20):
        category = list(CATEGORIES)[i % 5]
        _, (low, high), units = CATEGORIES[category]
        products.append({
            "id": f"P{i + 1:04d}",
            "category": category,
            "price": rng.uniform(low, high),
            "units": units * rng.uniform(0.7, 1.3),
            "peak": rng.uniform(0, 365),
        })

    # A separate generator, so that adding costs leaves all the other numbers as they were.
    cost_rng = random.Random(seed + 1)
    for p in products:
        p["cost"] = round(p["price"] * cost_rng.uniform(0.45, 0.75), 2)

    start = date(2022, 1, 1)
    store_size = {s: rng.uniform(0.75, 1.25) for s, _ in STORES}
    stock = {(s, p["id"]): int(p["units"] * 4) for s, _ in STORES for p in products}
    multiplier = {}
    rows = 0

    with path.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(COLUMNS)
        for n in range(days):
            day = start + timedelta(days=n)
            for store, region in STORES:
                weather = rng.choices(list(WEATHER), weights=[4, 3, 2, 1])[0]
                for p in products:
                    key = (store, p["id"])
                    # Prices change weekly and independently of demand, so the
                    # price effect can be estimated without bias.
                    if n % 7 == 0:
                        multiplier[key] = rng.uniform(0.8, 1.2)
                    promo = int(rng.random() < 0.12)
                    discount = rng.choice([10, 15, 20]) if promo else 0
                    price = round(p["price"] * multiplier[key], 2)
                    paid = price * (1 - discount / 100)
                    elasticity = CATEGORIES[p["category"]][0] + (PROMO_EXTRA if promo else 0)

                    expected = (
                        p["units"]
                        * store_size[store]
                        * WEEKDAY[day.weekday()]
                        * WEATHER[weather]
                        * (1 + 0.2 * math.cos(2 * math.pi * (n - p["peak"]) / 365))
                        * (paid / p["price"]) ** elasticity
                        * (1.15 if promo else 1.0)
                    )
                    demand = max(0, round(expected * rng.lognormvariate(0, 0.15)))

                    inventory = stock[key]
                    sold = min(demand, inventory)
                    # Restock towards about five days of normal demand.
                    target = p["units"] * store_size[store] * 5
                    ordered = max(0, int(target - (inventory - sold)))
                    stock[key] = inventory - sold + ordered

                    out.writerow([
                        day.isoformat(), store, p["id"], p["category"], region, inventory,
                        sold, ordered, round(expected * rng.lognormvariate(0, 0.1), 2), price,
                        discount, weather, promo, round(price * rng.uniform(0.92, 1.08), 2),
                        season(day), p["cost"],
                    ])
                    rows += 1
    return rows


if __name__ == "__main__":
    target = Path(__file__).with_name("sample_sales.csv")
    print(f"Wrote {generate(target):,} rows to {target}")
