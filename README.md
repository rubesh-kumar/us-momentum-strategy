# US Momentum Strategy

A rules-based monthly momentum rotation strategy for the S&P 500, with a FastAPI backend, React frontend, SQLite storage, and a full backtest engine.

Inspired by the Indian-market [Greenlight Momentum Strategy](https://github.com/rubesh-kumar/greenlight-dashboard). Same philosophy, different universe (S&P 500 instead of Nifty 500) and React/FastAPI instead of Streamlit.

## Strategy rules

1. **Regime filter (first).** Weekly SuperTrend on SPY (ATR period 1, multiplier 2.5).
   - Bull → eligible to enter.
   - Bear → sit in cash, liquidate open holdings.
2. **Rank the universe.** All S&P 500 names are ranked by 126-day (6-month) Rate of Change, descending.
3. **220-day SMA filter.** Each ranked name must trade above its 220-day SMA to be eligible.
4. **Entry.** On the 20th of each month (or the next trading day), buy the top 5 eligible names, equal dollar-weighted.
5. **FRR exit (Find, Rank, Replace).** Each rebalance, check held positions:
   - If a holding has fallen outside the top 10, sell it.
   - Refill vacated slots from the next best-ranked names that pass the SMA filter.
6. **Sizing.** $250 total capital, $50 per position × 5 positions. Fractional shares allowed.
7. **Costs.** 0.25% transaction cost per trade (matches Vested Basic plan).

## Stack

- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2.0, Pydantic 2, yfinance, APScheduler, pandas, numpy
- **Database**: SQLite (file-based, no server setup)
- **Frontend**: React 19 + TypeScript + Vite + Recharts
- **Market data**: Yahoo Finance via yfinance

## Setup

### Backend

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

### Frontend

```bash
cd frontend
npm install
```

## Running

### Backend

```bash
cd backend
.venv/bin/uvicorn app.main:app --reload --port 8000
```

API at `http://localhost:8000`. OpenAPI docs at `/docs`.

### Frontend

```bash
cd frontend
npm run dev
```

UI at `http://localhost:5173`. Vite proxies `/api/*` to the backend.

## First-run data load

The SQLite database ships empty. In the Backtest tab, click:
1. **Refresh universe** — pulls the current S&P 500 constituent list from Wikipedia (~503 tickers).
2. **Fetch prices** — downloads daily OHLCV from Yahoo Finance (~5 years, ~15 minutes).

After this, run backtests and view live rankings freely.

## Features

- **Backtest tab**: Equity curve (strategy vs SPY), red-shaded bear regime periods, metrics (CAGR, Sharpe, Sortino, Max DD, Calmar, win rate), rebalance history, trade log, regime-filter + SMA-filter toggles.
- **Current Rankings tab**: Live top-50 eligible S&P 500 names by 6-month ROC, with gold/silver color tiers for the top 5 (buy picks) and top 10 (hold threshold). Shows current market regime.

## Project layout

```
backend/
  app/
    main.py           FastAPI entrypoint, lifespan, routers
    config.py         pydantic-settings
    database.py       SQLAlchemy engine + SessionLocal
    models.py         Stock, PriceBar, FetchJob, BacktestRun
    schemas.py        Pydantic request/response shapes
    routers/
      data.py         universe refresh, price fetch, jobs
      backtest.py     /run, /runs
      signal.py       /current — live ranked top-N
      stocks.py       stock listing
    services/
      yahoo.py        Wikipedia S&P 500 scrape, yfinance batch download
      scheduler.py    APScheduler bootstrap
    strategy/
      signal.py       ROC, SMA, eligibility, ranking
      regime.py       weekly SuperTrend, daily→weekly resample
      backtest.py     rotation engine, FRR rules
      metrics.py      CAGR, Sharpe, Sortino, drawdown, etc.
  data/               SQLite database (gitignored)
frontend/
  src/
    App.tsx           tabbed shell
    lib/api.ts        typed API client
    components/
      DataPanel.tsx         universe/bars counters, fetch controls
      BacktestPanel.tsx     config form, run, result tables
      EquityChart.tsx       Recharts line + bear regime bands
      MetricsTable.tsx      strategy vs benchmark
      RankingsPanel.tsx     top-50 live rankings with color tiers
```

## Limitations

- **Survivorship bias**: the universe is the *current* S&P 500 membership, not point-in-time. A stock that was in the index in 2022 but removed since will not appear in the backtest. Real returns would be lower.
- **Dividends**: handled via `Adj Close` prices.
- **No slippage modeled** beyond the flat 0.25% transaction cost.
- **Risk-free rate = 0%** for Sharpe/Sortino.
- **Daily bars only**; execution assumed at close of the rebalance day.

## Deployment

The repo is set up to deploy as two services:

- **Frontend → Vercel** (static Vite build, free tier)
- **Backend → Render** (Python web service, free tier, uses the included `render.yaml` blueprint)

### Deploying the backend (Render)

1. Sign in to [Render](https://render.com) with your GitHub account.
2. **New → Blueprint** → select this repo. Render reads `render.yaml` and provisions `us-momentum-api`.
3. In the service's **Environment** tab, set `CORS_ORIGINS` to your Vercel URL once you have it (e.g. `https://us-momentum-strategy.vercel.app`).
4. First deploy takes ~5 min. Note the service URL (e.g. `https://us-momentum-api.onrender.com`).

### Deploying the frontend (Vercel)

1. Sign in to [Vercel](https://vercel.com) with your GitHub account.
2. **Add New → Project** → import this repo.
3. Set **Root Directory** to `frontend`. Vercel auto-detects Vite.
4. Add an environment variable: `VITE_API_BASE_URL` = your Render URL from above.
5. Deploy. First deploy takes ~1 min.

### First visit

The Render service starts with an empty database. Open the Vercel URL, go to the **Backtest** tab, click **Refresh universe** then **Fetch prices** (~15 min). After that the app works end-to-end.

### Free-tier caveats

- Render's free tier sleeps after 15 min idle; first request after sleep takes ~30 s to wake.
- The SQLite database on Render free is **ephemeral** — it may be wiped on a redeploy. Re-fetch prices after a redeploy. For persistent storage, upgrade to Render's Starter plan ($7/mo) and mount a persistent disk at `/opt/render/project/src/backend/data`.
- Yahoo Finance occasionally rate-limits cloud IPs. If a fetch fails, retry.

## Disclaimer

Personal research project. Not investment advice. Past backtest performance does not predict future results.
