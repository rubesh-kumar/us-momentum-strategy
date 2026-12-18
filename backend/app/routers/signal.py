"""Live-signal endpoint: current top-50 rankings, SMA eligibility, and bull/bear regime."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import yfinance as yf
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Stock
from app.schemas import CurrentSignalOut, RankedStockOut
from app.services.yahoo import load_adj_close_matrix
from app.strategy.regime import RegimeConfig, compute_daily_regime
from app.strategy.signal import (
    LOOKBACK_TRADING_DAYS,
    SMA_WINDOW_DAYS,
    compute_roc,
    compute_sma,
)

router = APIRouter(prefix="/api/signal", tags=["signal"])


@router.get("/current", response_model=CurrentSignalOut)
def current(
    limit: int = 50,
    sma_window: int = SMA_WINDOW_DAYS,
    roc_lookback: int = LOOKBACK_TRADING_DAYS,
    db: Session = Depends(get_db),
):
    stocks = db.execute(select(Stock)).scalars().all()
    if not stocks:
        raise HTTPException(400, "No universe loaded.")
    symbols = [s.symbol for s in stocks]
    meta = {s.symbol: s for s in stocks}

    # Enough warm-up: 2x whichever lookback is longer
    warmup = max(roc_lookback, sma_window) * 2
    history_start = date.today() - timedelta(days=warmup + 60)
    prices = load_adj_close_matrix(db, symbols, history_start)
    if prices.empty:
        raise HTTPException(400, "No price data. POST /api/data/prices/fetch first.")
    prices = prices.dropna(axis=1, how="all").ffill(limit=5)
    prices.index = pd.DatetimeIndex(prices.index)
    prices = prices.sort_index()

    as_of_ts = prices.index[-1]
    roc = compute_roc(prices, roc_lookback).iloc[-1]
    sma = compute_sma(prices, sma_window).iloc[-1]
    last_price = prices.iloc[-1]

    df = pd.DataFrame({"roc": roc, "price": last_price, "sma": sma}).dropna(subset=["roc", "price"])
    df["above_sma"] = (df["price"] > df["sma"]).fillna(False)
    df_sorted = df.sort_values("roc", ascending=False)

    # Strategy ranking: filter to eligible, then rank
    eligible_sorted = df_sorted[df_sorted["above_sma"]].head(limit)

    picks = eligible_sorted.head(5).index.tolist()
    rankings: list[RankedStockOut] = []
    for i, (symbol, row) in enumerate(eligible_sorted.iterrows(), start=1):
        m = meta.get(symbol)
        rankings.append(
            RankedStockOut(
                rank=i,
                symbol=symbol,
                name=m.name if m else None,
                sector=m.sector if m else None,
                roc_6mo=float(row["roc"]),
                price=float(row["price"]),
                sma_220=float(row["sma"]) if pd.notna(row["sma"]) else None,
                above_sma=bool(row["above_sma"]),
            )
        )

    # Regime: fetch SPY fresh for OHLC since DB only stores adj_close
    regime = "unknown"
    try:
        spy = yf.download(
            "SPY",
            start=(date.today() - timedelta(days=sma_window * 2)).isoformat(),
            end=(date.today() + timedelta(days=1)).isoformat(),
            auto_adjust=False,
            progress=False,
        )
        if not spy.empty:
            if isinstance(spy.columns, pd.MultiIndex):
                spy.columns = spy.columns.droplevel(1)
            ohlc = spy[["Open", "High", "Low", "Close"]].copy()
            ohlc.columns = ["open", "high", "low", "close"]
            daily_regime = compute_daily_regime(ohlc, RegimeConfig(atr_period=1, multiplier=2.5))
            if not daily_regime.empty:
                regime = "bull" if int(daily_regime.iloc[-1]) == 1 else "bear"
    except Exception:
        pass

    return CurrentSignalOut(
        as_of=as_of_ts.date(),
        regime=regime,
        regime_source="SuperTrend(ATR=1, mult=2.5) on weekly SPY",
        universe_size=len(symbols),
        ranked_count=int(df.shape[0]),
        eligible_count=int(df["above_sma"].sum()),
        picks=picks,
        top_rankings=rankings,
    )
