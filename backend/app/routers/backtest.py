"""Backtest orchestration endpoint."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import yfinance as yf
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import BacktestRun, Stock
from app.schemas import (
    BacktestRequest,
    BacktestResultOut,
    EquityPointOut,
    MetricsOut,
    RebalanceOut,
    RegimeSegmentOut,
    TradeOut,
)
from app.services.yahoo import load_adj_close_matrix
from app.strategy.backtest import BacktestConfig, RegimePoint, run_backtest
from app.strategy.metrics import compute_metrics, equity_to_series
from app.strategy.regime import RegimeConfig, compute_daily_regime
from app.strategy.signal import LOOKBACK_TRADING_DAYS

router = APIRouter(prefix="/api/backtest", tags=["backtest"])


def _fetch_spy_ohlc(start: date, end: date) -> pd.DataFrame:
    """Download SPY daily OHLC for both benchmark and regime inputs."""
    try:
        df = yf.download(
            "SPY",
            start=start.isoformat(),
            end=(end + timedelta(days=1)).isoformat(),
            auto_adjust=False,
            progress=False,
        )
        if df.empty:
            return pd.DataFrame()
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.droplevel(1)
        out = df[["Open", "High", "Low", "Close", "Adj Close"]].copy()
        out.columns = ["open", "high", "low", "close", "adj_close"]
        return out
    except Exception:
        return pd.DataFrame()


def _regime_segments(regime_curve: list[RegimePoint]) -> list[RegimeSegmentOut]:
    """Compress per-day regime points into contiguous segments for UI shading."""
    if not regime_curve:
        return []
    segments: list[RegimeSegmentOut] = []
    seg_start = regime_curve[0].date
    seg_dir = regime_curve[0].direction
    prev_date = regime_curve[0].date
    for pt in regime_curve[1:]:
        if pt.direction != seg_dir:
            segments.append(
                RegimeSegmentOut(start=seg_start, end=prev_date, regime="bull" if seg_dir == 1 else "bear")
            )
            seg_start = pt.date
            seg_dir = pt.direction
        prev_date = pt.date
    segments.append(
        RegimeSegmentOut(start=seg_start, end=prev_date, regime="bull" if seg_dir == 1 else "bear")
    )
    return segments


@router.post("/run", response_model=BacktestResultOut)
def run(req: BacktestRequest, db: Session = Depends(get_db)):
    universe = [s for (s,) in db.execute(select(Stock.symbol)).all()]
    if not universe:
        raise HTTPException(status_code=400, detail="No universe loaded. POST /api/data/universe.")

    end_date = req.end_date or date.today()
    # Warm-up: cover whichever is longer — the ROC lookback or the SMA window.
    # Multiply by 2 to convert trading days to calendar days with headroom.
    warmup_trading_days = max(LOOKBACK_TRADING_DAYS, req.sma_window if req.use_sma_filter else 0)
    history_start = req.start_date - timedelta(days=warmup_trading_days * 2)

    prices = load_adj_close_matrix(db, universe, history_start)
    if prices.empty:
        raise HTTPException(status_code=400, detail="No price data loaded. POST /api/data/prices/fetch.")
    prices = prices.dropna(axis=1, how="all")

    # SPY OHLC for both benchmark and regime. Extend start so weekly SuperTrend has warm-up.
    spy = _fetch_spy_ohlc(history_start, end_date)
    benchmark_series = spy["adj_close"] if not spy.empty else pd.Series(dtype=float)

    regime_series = pd.Series(dtype=int)
    current_regime = "unknown"
    if req.use_regime_filter and not spy.empty:
        regime_series = compute_daily_regime(
            spy,
            RegimeConfig(atr_period=req.regime_atr_period, multiplier=req.regime_multiplier),
        )
        if not regime_series.empty:
            current_regime = "bull" if int(regime_series.iloc[-1]) == 1 else "bear"

    config = BacktestConfig(
        start_date=req.start_date,
        end_date=end_date,
        initial_capital=req.initial_capital,
        num_positions=req.num_positions,
        position_dollars=req.position_dollars,
        top_n_hold=req.top_n_hold,
        transaction_cost_rate=req.transaction_cost_bps / 10000.0,
        use_regime_filter=req.use_regime_filter,
        regime_atr_period=req.regime_atr_period,
        regime_multiplier=req.regime_multiplier,
        use_sma_filter=req.use_sma_filter,
        sma_window=req.sma_window,
    )

    result = run_backtest(prices, config, benchmark=benchmark_series, regime=regime_series)

    if not result.equity_curve:
        raise HTTPException(status_code=400, detail="Backtest produced no equity points — check date range and loaded price history.")

    strat_series = equity_to_series(result.equity_curve)
    bench_series = equity_to_series(result.benchmark_curve)
    strat_m = compute_metrics(strat_series)
    bench_m = compute_metrics(bench_series) if len(bench_series) else compute_metrics(strat_series * 0 + req.initial_capital)

    run_row = BacktestRun(
        start_date=req.start_date,
        end_date=end_date,
        initial_capital=req.initial_capital,
        num_positions=req.num_positions,
        lookback_days=LOOKBACK_TRADING_DAYS,
        transaction_cost_bps=req.transaction_cost_bps,
        final_equity=strat_m.final_equity,
        cagr=strat_m.cagr,
        sharpe=strat_m.sharpe,
        max_drawdown=strat_m.max_drawdown,
        win_rate=strat_m.win_rate,
        benchmark_cagr=bench_m.cagr,
        benchmark_final_equity=bench_m.final_equity,
        notes=f"regime_filter={req.use_regime_filter}; ATR={req.regime_atr_period}; mult={req.regime_multiplier}",
    )
    db.add(run_row)
    db.commit()
    db.refresh(run_row)

    notes = [
        "S&P 500 universe is current constituents (survivorship bias present).",
        "Fractional shares allowed. Dividends reinvested via adjusted close.",
        "Trade price: close of the 20th (or next trading day).",
        f"Transaction cost: {req.transaction_cost_bps} bps per side ({req.transaction_cost_bps/100:.2f}%).",
        "Sharpe/Sortino use risk-free rate = 0%.",
    ]
    if req.use_regime_filter:
        notes.append(
            f"Bear-market filter ON — SuperTrend(ATR={req.regime_atr_period}, mult={req.regime_multiplier}) on weekly SPY. "
            "Bear days liquidate holdings; new entries blocked until regime flips bull."
        )
    else:
        notes.append("Bear-market filter OFF — strategy runs regardless of regime.")
    if req.use_sma_filter:
        notes.append(
            f"Trend filter ON — stocks only eligible when adj close > {req.sma_window}-day SMA. "
            "Fewer than 5 eligible names => unfilled slots held as cash."
        )
    else:
        notes.append("Trend filter OFF — ranking uses the full universe regardless of SMA.")

    return BacktestResultOut(
        run_id=run_row.id,
        start_date=req.start_date,
        end_date=end_date,
        strategy_metrics=MetricsOut(**strat_m.__dict__),
        benchmark_metrics=MetricsOut(**bench_m.__dict__),
        equity_curve=[EquityPointOut(date=p.date, equity=p.equity) for p in result.equity_curve],
        benchmark_curve=[EquityPointOut(date=p.date, equity=p.equity) for p in result.benchmark_curve],
        trades=[TradeOut(**t.__dict__) for t in result.trades],
        rebalances=[RebalanceOut(**r.__dict__) for r in result.rebalances],
        regime_segments=_regime_segments(result.regime_curve),
        regime_filter_applied=req.use_regime_filter,
        current_regime=current_regime,
        notes=notes,
    )


@router.get("/runs")
def list_runs(db: Session = Depends(get_db)):
    runs = db.execute(select(BacktestRun).order_by(BacktestRun.created_at.desc()).limit(20)).scalars().all()
    return [
        {
            "id": r.id,
            "created_at": r.created_at,
            "start_date": r.start_date,
            "end_date": r.end_date,
            "cagr": r.cagr,
            "sharpe": r.sharpe,
            "max_drawdown": r.max_drawdown,
            "win_rate": r.win_rate,
            "final_equity": r.final_equity,
            "benchmark_cagr": r.benchmark_cagr,
            "benchmark_final_equity": r.benchmark_final_equity,
            "notes": r.notes,
        }
        for r in runs
    ]
