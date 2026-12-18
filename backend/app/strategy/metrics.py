"""Performance metrics for a backtest equity curve."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


@dataclass
class PerformanceMetrics:
    final_equity: float
    total_return: float
    cagr: float
    sharpe: float
    sortino: float
    max_drawdown: float
    calmar: float
    win_rate: float
    best_day: float
    worst_day: float
    volatility_annualized: float


def equity_to_series(equity_curve) -> pd.Series:
    if not equity_curve:
        return pd.Series(dtype=float)
    return pd.Series(
        [pt.equity for pt in equity_curve],
        index=pd.DatetimeIndex([pt.date for pt in equity_curve]),
    )


def compute_metrics(equity: pd.Series, risk_free_rate: float = 0.0) -> PerformanceMetrics:
    """Compute performance metrics from a daily equity series."""
    if len(equity) < 2:
        return PerformanceMetrics(
            final_equity=float(equity.iloc[-1]) if len(equity) else 0.0,
            total_return=0.0, cagr=0.0, sharpe=0.0, sortino=0.0,
            max_drawdown=0.0, calmar=0.0, win_rate=0.0,
            best_day=0.0, worst_day=0.0, volatility_annualized=0.0,
        )

    start_val = float(equity.iloc[0])
    end_val = float(equity.iloc[-1])
    total_return = end_val / start_val - 1.0

    days = (equity.index[-1] - equity.index[0]).days
    years = max(days / 365.25, 1e-9)
    cagr = (end_val / start_val) ** (1 / years) - 1 if start_val > 0 else 0.0

    daily_returns = equity.pct_change().dropna()
    if len(daily_returns) == 0:
        vol = 0.0
        sharpe = 0.0
        sortino = 0.0
        win_rate = 0.0
        best_day = 0.0
        worst_day = 0.0
    else:
        vol = float(daily_returns.std() * np.sqrt(TRADING_DAYS_PER_YEAR))
        rf_daily = risk_free_rate / TRADING_DAYS_PER_YEAR
        excess = daily_returns - rf_daily
        sharpe = float(excess.mean() / excess.std() * np.sqrt(TRADING_DAYS_PER_YEAR)) if excess.std() > 0 else 0.0
        downside = daily_returns[daily_returns < 0]
        sortino = float(daily_returns.mean() / downside.std() * np.sqrt(TRADING_DAYS_PER_YEAR)) if len(downside) > 1 and downside.std() > 0 else 0.0
        win_rate = float((daily_returns > 0).sum() / len(daily_returns))
        best_day = float(daily_returns.max())
        worst_day = float(daily_returns.min())

    running_max = equity.cummax()
    drawdown = equity / running_max - 1.0
    max_dd = float(drawdown.min()) if len(drawdown) else 0.0
    calmar = (cagr / abs(max_dd)) if max_dd < 0 else 0.0

    return PerformanceMetrics(
        final_equity=end_val,
        total_return=total_return,
        cagr=cagr,
        sharpe=sharpe,
        sortino=sortino,
        max_drawdown=max_dd,
        calmar=calmar,
        win_rate=win_rate,
        best_day=best_day,
        worst_day=worst_day,
        volatility_annualized=vol,
    )
