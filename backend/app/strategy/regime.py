"""Bear-market regime detection using SuperTrend on weekly SPY.

SuperTrend formula (reference: TradingView convention):
  ATR = rolling(True Range, period)
  HL2 = (high + low) / 2
  basic_upper = HL2 + multiplier * ATR
  basic_lower = HL2 - multiplier * ATR
  Final bands are "sticky" — only tighten.
  Direction flips when close crosses the opposing band.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    return tr


def supertrend(
    ohlc: pd.DataFrame,
    atr_period: int = 1,
    multiplier: float = 2.5,
) -> pd.DataFrame:
    """Compute SuperTrend. Input: DataFrame with columns ['high','low','close'].
    Returns DataFrame with columns ['supertrend', 'direction'] where direction is +1 (bull) or -1 (bear).
    """
    high = ohlc["high"].astype(float)
    low = ohlc["low"].astype(float)
    close = ohlc["close"].astype(float)

    tr = true_range(high, low, close)
    atr = tr.rolling(window=atr_period, min_periods=1).mean()

    hl2 = (high + low) / 2.0
    basic_upper = hl2 + multiplier * atr
    basic_lower = hl2 - multiplier * atr

    final_upper = basic_upper.copy()
    final_lower = basic_lower.copy()

    # Vectorized is hard here due to the recursive sticky-band logic — use a loop
    n = len(close)
    for i in range(1, n):
        if basic_upper.iloc[i] < final_upper.iloc[i - 1] or close.iloc[i - 1] > final_upper.iloc[i - 1]:
            final_upper.iloc[i] = basic_upper.iloc[i]
        else:
            final_upper.iloc[i] = final_upper.iloc[i - 1]

        if basic_lower.iloc[i] > final_lower.iloc[i - 1] or close.iloc[i - 1] < final_lower.iloc[i - 1]:
            final_lower.iloc[i] = basic_lower.iloc[i]
        else:
            final_lower.iloc[i] = final_lower.iloc[i - 1]

    st_val = pd.Series(index=close.index, dtype=float)
    direction = pd.Series(index=close.index, dtype=int)

    # Seed on first bar: use close vs. mid to pick an initial side
    if close.iloc[0] > hl2.iloc[0]:
        direction.iloc[0] = 1
        st_val.iloc[0] = final_lower.iloc[0]
    else:
        direction.iloc[0] = -1
        st_val.iloc[0] = final_upper.iloc[0]

    for i in range(1, n):
        if direction.iloc[i - 1] == -1:
            # Was bearish, tracking final_upper
            if close.iloc[i] > final_upper.iloc[i]:
                direction.iloc[i] = 1
                st_val.iloc[i] = final_lower.iloc[i]
            else:
                direction.iloc[i] = -1
                st_val.iloc[i] = final_upper.iloc[i]
        else:
            # Was bullish, tracking final_lower
            if close.iloc[i] < final_lower.iloc[i]:
                direction.iloc[i] = -1
                st_val.iloc[i] = final_upper.iloc[i]
            else:
                direction.iloc[i] = 1
                st_val.iloc[i] = final_lower.iloc[i]

    return pd.DataFrame({"supertrend": st_val, "direction": direction})


def daily_to_weekly(daily_ohlc: pd.DataFrame) -> pd.DataFrame:
    """Resample daily OHLC into weekly bars (week ending Friday)."""
    df = daily_ohlc.copy()
    df.index = pd.DatetimeIndex(df.index)
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    weekly = df.resample("W-FRI").agg(agg).dropna(how="any")
    return weekly


@dataclass
class RegimeConfig:
    atr_period: int = 1
    multiplier: float = 2.5


def compute_daily_regime(daily_spy_ohlc: pd.DataFrame, cfg: RegimeConfig | None = None) -> pd.Series:
    """Produce a per-trading-day regime series (+1 bull, -1 bear) from daily SPY OHLC.
    SuperTrend is computed on weekly bars; the latest completed weekly signal is
    forward-filled across trading days.
    """
    cfg = cfg or RegimeConfig()
    weekly = daily_to_weekly(daily_spy_ohlc)
    if weekly.empty:
        return pd.Series(dtype=int)
    st = supertrend(weekly, atr_period=cfg.atr_period, multiplier=cfg.multiplier)
    daily_idx = pd.DatetimeIndex(daily_spy_ohlc.index)
    daily_regime = st["direction"].reindex(daily_idx, method="ffill")
    # Any days before the first weekly signal: treat as bull by default
    daily_regime = daily_regime.fillna(1).astype(int)
    return daily_regime
