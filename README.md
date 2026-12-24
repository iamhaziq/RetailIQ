# RetailIQ

Inventory forecasting and pricing intelligence for retail managers. A final-year project.

- **Forecast:** LightGBM demand forecasts for 7, 14 and 28 days, with likely ranges, reorder
  suggestions and stockout warnings.
- **Pricing:** price elasticity per category and recommended prices within margin and competitor limits.
- **News:** market news from SerpAPI, rated High, Medium or Low by Gemini, with manager adjustments.
- **Assistant:** answers questions using only the system's own data.
- **Data and access:** CSV upload, CSV export, login with three roles.

Built with FastAPI, SQLite, LightGBM, React and Recharts.

## Set up (macOS or Linux)

You need Python 3.13 and Node.js 22 or newer.

### 1. Keys

Create a file named `.env` in this folder. It is ignored by Git; never commit it.

```
GEMINI_KEY=your-gemini-key
SERP_API_KEY=your-serpapi-key
```

Only the News and Assistant pages need them. Optional: `NEWS_COUNTRY` (default `us`),
`GEMINI_MODEL`, `JWT_SECRET`, `DATABASE_URL`.

### 2. Backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

macOS only: LightGBM needs OpenMP. Run `brew install libomp`, or without Homebrew:

```bash
./fix_lightgbm_mac.sh
```

Create the sample data and your account (you will be asked for a password), then start:

```bash
.venv/bin/python ../data/generate.py
.venv/bin/python -m app.seed
.venv/bin/python -m app.users add yourname admin
.venv/bin/uvicorn app.main:app
```

### 3. Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>, sign in, press **Train forecast**, then **Recommend prices** on the
Pricing page.

## Roles

| Role | Can change |
|---|---|
| `admin` | Everything, including uploading data |
| `inventory_manager` | Train forecasts |
| `purchasing_manager` | Prices, news and forecast adjustments |

Every signed-in user can view all pages, ask the assistant and export.

## Tests

```bash
cd backend && .venv/bin/python -m pytest
```

The tests use a temporary database and do not call Gemini or SerpAPI.

## About the data and results

The sample data is **synthetic**, made by `data/generate.py` with a price effect that is set in
advance, so the estimates can be checked against it. It shows that the software works. It says
nothing about accuracy in real shops.

On this data, in rolling tests over the last 112 days, forecast error (WAPE) per product and store
was about 15% for LightGBM, 16% for a simple Ridge regression and 39% for "same day last week".
Those figures assume future prices are known. The live forecast assumes prices stay unchanged, and
tested that way the error is 26% to 32%, because the sample prices change every week.

## Limitations

- A CSV without the optional `Unit Cost` column has cost assumed to be 60% of price, which
  strongly affects recommended prices.
- Stock counts as surplus, and goes to clearance, when it would last over twice as long as usual for
  that product, or over 180 days. A shop that has always held too much is only caught by the second rule.
- Prices are only recommended for categories where past sales clearly fall as price rises. The Kaggle
  dataset shows no such effect, so it gets no recommendations.
- Orders still on their way are worked out from stock movements, because the CSV has no arrival dates.
  Where those are unclear, orders are assumed to take the supplier lead time chosen on the page.
- Forecasts leave out weather, which is not known in advance.
- News ratings are made by AI from headlines only.
- Meant to run on your own computer. It has no HTTPS, password reset or database migrations.
