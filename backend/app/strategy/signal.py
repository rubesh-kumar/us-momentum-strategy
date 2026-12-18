"""Momentum signal: 6-month Rate of Change (ROC), 220-SMA trend filter, and ranking."""

from __future__ import annotations

import pandas as pd

LOOKBACK_TRADING_DAYS = 126  # ~6 months of trading days
SMA_WINDOW_DAYS = 220


def compute_roc(prices: pd.DataFrame, lookback: int = LOOKBACK_TRADING_DAYS) -> pd.DataFrame:
    """ROC = (price_today / price_lookback_ago) - 1. prices: wide DataFrame."""
    return prices.pct_change(lookback, fill_method=None)


def compute_sma(prices: pd.DataFrame, window: int = SMA_WINDOW_DAYS) -> pd.DataFrame:
    """Simple moving average of adjusted closes over `window` trading days."""
    return prices.rolling(window=window, min_periods=window).mean()


def eligibility_mask(prices: pd.DataFrame, window: int = SMA_WINDOW_DAYS) -> pd.DataFrame:
    """Boolean DataFrame: True where price > its own `window`-day SMA on that day."""
    sma = compute_sma(prices, window)
    return (prices > sma).fillna(False)


def rank_on(
    roc_row: pd.Series,
    universe: list[str] | None = None,
    eligible: pd.Series | None = None,
) -> pd.Series:
    """Rank a single row of ROCs in descending order (1 = top). NaN stays NaN.
    If `eligible` is given, only stocks with eligible==True are ranked.
    """
    series = roc_row.copy()
    if universe is not None:
        series = series.reindex(universe)
    series = series.dropna()
    if eligible is not None:
        keep = eligible.reindex(series.index).fillna(False)
        series = series[keep]
    return series.rank(ascending=False, method="first")


def top_n(
    roc_row: pd.Series,
    n: int,
    universe: list[str] | None = None,
    eligible: pd.Series | None = None,
) -> list[str]:
    """Return top-N symbols for a given ROC snapshot, optionally pre-filtered by `eligible`."""
    series = roc_row.copy()
    if universe is not None:
        series = series.reindex(universe)
    series = series.dropna()
    if eligible is not None:
        keep = eligible.reindex(series.index).fillna(False)
        series = series[keep]
    return series.sort_values(ascending=False).head(n).index.tolist()
