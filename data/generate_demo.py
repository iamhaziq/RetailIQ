"""Demo data for presenting RetailIQ: named products, each set up to show one feature.

Synthetic, like generate.py. The numbers are staged for a demonstration and say
nothing about accuracy on real shops. Writes demo_sales.csv (upload this) and
demo_with_errors.csv (to show the upload checks).
"""

import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

from generate import COLUMNS, PROMO_EXTRA, WEATHER, WEEKDAY, season

END = date(2026, 12, 24)
DAYS = 731
STORES = [("Downtown", "Central", 1.2), ("City Mall", "North", 1.1), ("Airport", "East", 0.85), ("Riverside", "South", 0.9)]
ELASTICITY = {"Groceries": -1.4, "Electronics": -2.5, "Clothing": -2.0, "Toys": -2.2, "Home & Kitchen": -1.8}
NORMAL_COVER = 13  # days of stock kept on the shelf
SURPLUS_COVER = 40

# name, category, price, cost as share of price, competitor as share of price,
# units per store per day, story
PRODUCTS = [
    ("Basmati Rice 5kg", "Groceries", 14.90, 0.68, 1.02, 60, ""),
    ("Olive Oil 1L", "Groceries", 9.50, 0.62, 1.12, 45, ""),
    ("Whole Milk 2L", "Groceries", 3.20, 0.66, 1.00, 95, "low_stock"),
    ("Arabica Coffee 500g", "Groceries", 12.40, 0.55, 0.90, 35, ""),
    ("Gift Chocolate Box", "Groceries", 11.90, 0.50, 1.04, 30, "holiday"),
    ("Wireless Earbuds", "Electronics", 49.90, 0.45, 0.96, 28, ""),
    ("Bluetooth Speaker", "Electronics", 39.90, 0.72, 1.14, 22, ""),
    ("Smart Watch", "Electronics", 89.00, 0.58, 1.00, 16, "trending"),
    ("USB-C Charger 65W", "Electronics", 24.90, 0.70, 0.75, 34, ""),
    ("MP3 Player", "Electronics", 34.00, 0.65, 1.00, 14, "discontinued"),
    ("Winter Parka", "Clothing", 79.00, 0.52, 1.05, 24, "winter_low"),
    ("Cotton T-Shirt", "Clothing", 12.90, 0.40, 0.95, 40, "summer_surplus"),
    ("Slim Fit Jeans", "Clothing", 34.90, 0.50, 1.00, 32, ""),
    ("Running Shoes", "Clothing", 59.00, 0.70, 1.12, 26, ""),
    ("Building Blocks Set", "Toys", 29.90, 0.55, 1.03, 36, "holiday_order"),
    ("RC Racing Car", "Toys", 42.00, 0.68, 1.10, 18, "holiday"),
    ("Plush Teddy Bear", "Toys", 15.90, 0.45, 0.97, 30, "holiday"),
    ("Jigsaw Puzzle 1000", "Toys", 13.50, 0.42, 1.00, 20, "surplus"),
    ("Electric Kettle", "Home & Kitchen", 27.90, 0.55, 1.02, 24, ""),
    ("Air Fryer 4L", "Home & Kitchen", 74.00, 0.60, 1.08, 18, "trending"),
    ("Nonstick Pan Set", "Home & Kitchen", 45.00, 0.48, 0.92, 20, ""),
    ("LED Desk Lamp", "Home & Kitchen", 19.90, 0.50, 1.00, 22, ""),
    ("Desk Fan 16in", "Home & Kitchen", 32.00, 0.55, 0.95, 18, "summer_surplus"),
]

# Stock at the end of the data, in days of sales, for the reorder screen. Other
# stores and products stay well stocked.
ENDING_COVER = {
    "Whole Milk 2L": {"Downtown": 1.5, "City Mall": 2, "Airport": 2.5},
    "Winter Parka": {"Downtown": 2, "City Mall": 3},
    "Building Blocks Set": {"Downtown": 5.2, "City Mall": 5.2, "Riverside": 5.2},
}


def shape(story: str, day: date, n: int) -> float:
    """How demand for a product moves over time."""
    midsummer = math.cos(2 * math.pi * (day.timetuple().tm_yday - 196) / 365)
    if story == "winter_low":
        return 1 - 0.45 * midsummer
    if story == "summer_surplus":
        return 1 + 0.45 * midsummer
    if story in ("holiday", "holiday_order"):
        return 1.45 if day.month == 12 else 1.15 if day.month == 11 else 1.0
    if story == "trending":
        return 0.7 + 0.8 * n / DAYS
    return 1 + 0.08 * midsummer


def generate(path: Path, seed: int = 7) -> int:
    rng = random.Random(seed)
    start = END - timedelta(days=DAYS - 1)
    stock = {}
    rows = 0

    with path.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(COLUMNS)
        multiplier = {}
        for n in range(DAYS):
            day = start + timedelta(days=n)
            left_days = DAYS - 1 - n  # 0 on the last day
            for store, region, size in STORES:
                weather = rng.choices(list(WEATHER), weights=[4, 3, 2, 1])[0]
                for name, category, base, cost, rival, units, story in PRODUCTS:
                    if story == "discontinued" and left_days < 90:
                        continue
                    key = (store, name)
                    usual = units * size * shape(story, day, n)

                    # Weekly price changes teach the model the price effect. The
                    # last two weeks hold the price shown on the Pricing page.
                    if n % 7 == 0:
                        multiplier[key] = rng.uniform(0.8, 1.2)
                    settled = left_days < 14
                    price = base if settled else round(base * multiplier[key], 2)
                    promo = int(not settled and rng.random() < 0.12)
                    discount = rng.choice([10, 15, 20]) if promo else 0
                    elasticity = ELASTICITY[category] + (PROMO_EXTRA if promo else 0)
                    competitor = price * (rival * rng.uniform(0.99, 1.01) if settled else rng.uniform(0.92, 1.08))

                    expected = (
                        usual
                        * WEEKDAY[day.weekday()]
                        * WEATHER[weather]
                        * (price * (1 - discount / 100) / base) ** elasticity
                        * (1.15 if promo else 1.0)
                    )
                    demand = max(0, round(expected * rng.lognormvariate(0, 0.12)))

                    inventory = stock.get(key, round(usual * NORMAL_COVER))
                    sold = min(demand, inventory)

                    surplus = story in ("surplus", "summer_surplus") and left_days < 45
                    cover = SURPLUS_COVER if surplus else NORMAL_COVER
                    low = ENDING_COVER.get(name, {}).get(store)
                    if low is not None and left_days < 10:  # deliveries fall behind
                        cover = low + (NORMAL_COVER - low) * left_days / 10
                    ordered = max(0, round(usual * cover) - (inventory - sold))
                    stock[key] = inventory - sold + ordered

                    out.writerow([
                        day.isoformat(), store, name, category, region, inventory,
                        sold, ordered, round(expected, 2), price,
                        discount, weather, promo, round(competitor, 2),
                        season(day), round(base * cost, 2),
                    ])
                    rows += 1
    return rows


def with_errors(source: Path, path: Path) -> None:
    """A short copy of the data with four typical mistakes in it."""
    with source.open(newline="") as f:
        reader = csv.reader(f)
        rows = [next(reader) for _ in range(13)]
    column = rows[0].index
    rows[3][column("Price")] = "0"
    rows[5][column("Units Sold")] = "-4"
    rows[8][column("Date")] = "31/12/2026"
    rows[11] = list(rows[10])
    with path.open("w", newline="") as f:
        csv.writer(f).writerows(rows)


if __name__ == "__main__":
    here = Path(__file__).parent
    print(f"Wrote {generate(here / 'demo_sales.csv'):,} rows to demo_sales.csv")
    with_errors(here / "demo_sales.csv", here / "demo_with_errors.csv")
    print("Wrote demo_with_errors.csv")
