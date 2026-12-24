# RetailIQ demo walkthrough

Synthetic data staged for a presentation: 23 products, 5 categories, 4 stores, 25 Dec 2024 to
24 Dec 2026. Say on camera that it is generated, and that its accuracy says nothing about real shops.

Make the files with `backend/.venv/bin/python data/generate_demo.py`.

## Before recording

1. Back up your current database, because uploading replaces its sales data:
   `cp backend/retailiq.db backend/retailiq.backup.db`
2. Start the app and sign in as an `admin`.
3. Do one full practice run: upload, train, recommend prices. Training takes a while.

## 1. Data page

- Upload `demo_with_errors.csv` (tick "Replace all"). It is refused with four line-by-line errors:
  zero price, negative units, wrong date format, repeated row. Nothing is replaced.
- Upload `demo_sales.csv`. 66,892 rows, 23 products.
- Point out the warning: the MP3 Player stopped selling, so it gets no forecast, reorder or price.

## 2. Forecast page

Press **Train forecast**.

| Show | How | What to say |
|---|---|---|
| Accuracy | Tiles at the top, 14 days | About 13% error against 38% for "same day last week". About 28% if future prices are unknown. |
| Post-holiday drop | Category: Toys, 28 days | Christmas demand falls away in the coming weeks. |
| One product | Product: Winter Parka | A seasonal item near its winter peak. |
| One store | Product: Whole Milk 2L, Store: Downtown | The most detailed level. |

## 3. Reorder suggestions (same page, lead time 5 days)

| Product | Status | Story |
|---|---|---|
| Whole Milk 2L (Downtown, City Mall, Airport) | Stockout risk | Deliveries have fallen behind. |
| Winter Parka (Downtown, City Mall) | Stockout risk | Winter demand has outrun stock. |
| Building Blocks Set (Downtown, City Mall) | Order now | Holiday toy, about six days of cover left. |

Clear the Product and Store filters first. Changing lead time to 7 or 14 days shows more items at risk.

## 4. Pricing page

Press **Recommend prices**.

| Product | Now → recommended | Story |
|---|---|---|
| Wireless Earbuds | 49.90 → 40.92 | Good margin: cut the price, sell far more. Largest profit gain. The app warns to order stock first. |
| Running Shoes | 59.00 → 70.80 | Thin margin, competitor dearer: raise it. Profit up, revenue down. |
| Cotton T-Shirt | 12.90 → 10.44 | Summer stock left over in December: clearance. |
| Desk Fan 16in | 32.00 → 25.87 | Clearance. Profit falls, but surplus stock turns into cash. |
| USB-C Charger 65W | 24.90 → 23.24 | Competitor is very cheap. The 25% margin floor stops the app following. |
| Slim Fit Jeans | 34.90 → 35.12 | Already priced about right. |

- Accept one, dismiss one, then Undo.
- In the elasticity table: Electronics reacts most to price, Groceries least, and every category
  reacts more during promotions.

## 5. News page (needs both API keys)

Refresh once (uses 5 SerpAPI searches). Headlines are live, so check them before recording.
Add an adjustment such as **Toys -10%**, note "post-holiday slowdown", then return to the Forecast
page to show the dashed adjusted line. Delete it afterwards if you record again.

## 6. Assistant page (needs the Gemini key)

- "What should I order first?"
- "Do I need to order more Winter Parkas?"
- "Which price change would earn the most?"
- "How accurate is the toy forecast?"
- "Which products should I put on clearance?"

## After recording

Restore your old data: stop the backend, then `cp backend/retailiq.backup.db backend/retailiq.db`.
