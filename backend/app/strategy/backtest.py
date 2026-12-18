"""FRR momentum backtest engine.

Rules:
- Rebalance monthly on the 20th (or next trading day)
- Universe: S&P 500
- Rank by 6-month ROC, descending
- Initial entry: buy top 5 at $50 each
- FRR exit: a holding stays if ranked in top 10; otherwise replace with
  highest-ranked top-5 stock not already held
- Fractional shares allowed
- 0.25% transaction cost per side
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from app.strategy.signal import (
    LOOKBACK_TRADING_DAYS,
    SMA_WINDOW_DAYS,
    compute_roc,
    eligibility_mask,
    top_n,
)


@dataclass
class Trade:
    date: date
    symbol: str
    side: str  # "buy" | "sell"
    price: float
    shares: float
    cash_flow: float  # negative for buy, positive for sell (after fees)
    cost: float  # transaction cost paid


@dataclass
class EquityPoint:
    date: date
    equity: float
    cash: float
    holdings_value: float


@dataclass
class RebalanceSnapshot:
    date: date
    holdings: list[str]
    equity: float


@dataclass
class BacktestConfig:
    start_date: date
    end_date: date
    initial_capital: float = 250.0
    num_positions: int = 5
    position_dollars: float = 50.0
    top_n_hold: int = 10
    lookback_days: int = LOOKBACK_TRADING_DAYS
    transaction_cost_rate: float = 0.0025  # 25 bps
    rebalance_day_of_month: int = 20
    use_regime_filter: bool = True
    regime_atr_period: int = 1
    regime_multiplier: float = 2.5
    use_sma_filter: bool = True
    sma_window: int = SMA_WINDOW_DAYS


@dataclass
class RegimePoint:
    date: date
    direction: int  # +1 bull, -1 bear


@dataclass
class BacktestResult:
    config: BacktestConfig
    equity_curve: list[EquityPoint]
    trades: list[Trade]
    rebalances: list[RebalanceSnapshot]
    benchmark_curve: list[EquityPoint] = field(default_factory=list)
    regime_curve: list[RegimePoint] = field(default_factory=list)


def _rebalance_dates(prices: pd.DataFrame, start: date, end: date, day: int) -> list[pd.Timestamp]:
    """Trading days that are on-or-after the Nth day of each month, within [start, end]."""
    dates: list[pd.Timestamp] = []
    idx = prices.index
    if len(idx) == 0:
        return dates
    cursor = pd.Timestamp(start.replace(day=1))
    end_ts = pd.Timestamp(end)
    while cursor <= end_ts:
        target = cursor.replace(day=min(day, cursor.days_in_month))
        candidates = idx[(idx >= target) & (idx <= end_ts)]
        if len(candidates) > 0:
            candidate = candidates[0]
            # Ensure it's in the current month (not pushed into the next)
            if candidate.month == cursor.month and candidate.year == cursor.year:
                dates.append(candidate)
        cursor = (cursor + pd.offsets.MonthBegin(1))
    # Dedupe just in case and only keep those >= start
    start_ts = pd.Timestamp(start)
    seen: set = set()
    out: list[pd.Timestamp] = []
    for d in dates:
        if d >= start_ts and d not in seen:
            seen.add(d)
            out.append(d)
    return out


def _execute_sell(holdings: dict[str, float], symbol: str, price: float, cost_rate: float, trade_date: date) -> tuple[float, Trade]:
    shares = holdings.pop(symbol)
    gross = shares * price
    cost = gross * cost_rate
    proceeds = gross - cost
    return proceeds, Trade(
        date=trade_date, symbol=symbol, side="sell",
        price=price, shares=shares, cash_flow=proceeds, cost=cost,
    )


def _execute_buy(holdings: dict[str, float], symbol: str, price: float, dollars: float, cost_rate: float, trade_date: date) -> tuple[float, Trade]:
    cost = dollars * cost_rate
    net_to_invest = dollars - cost
    shares = net_to_invest / price
    holdings[symbol] = holdings.get(symbol, 0.0) + shares
    return -dollars, Trade(
        date=trade_date, symbol=symbol, side="buy",
        price=price, shares=shares, cash_flow=-dollars, cost=cost,
    )


def _portfolio_value(cash: float, holdings: dict[str, float], prices_row: pd.Series) -> tuple[float, float]:
    holdings_value = sum(shares * prices_row.get(sym, 0.0) for sym, shares in holdings.items() if pd.notna(prices_row.get(sym)))
    return cash + holdings_value, holdings_value


def run_backtest(
    prices: pd.DataFrame,
    config: BacktestConfig,
    benchmark: pd.Series | None = None,
    regime: pd.Series | None = None,
) -> BacktestResult:
    """Run the FRR momentum backtest. `prices` is a wide DataFrame of adjusted closes.
    `regime` is an optional per-day Series of +1 (bull) / -1 (bear). When provided
    and `config.use_regime_filter` is True, bear days force a liquidation and
    block new entries until the regime flips back to bull.
    """
    prices = prices.copy()
    prices.index = pd.DatetimeIndex(prices.index)
    prices = prices.sort_index()
    # Forward-fill up to 5 days so a one-off missing bar doesn't zero out holdings
    prices = prices.ffill(limit=5)

    roc = compute_roc(prices, config.lookback_days)
    eligibility = (
        eligibility_mask(prices, config.sma_window)
        if config.use_sma_filter
        else pd.DataFrame(True, index=prices.index, columns=prices.columns)
    )
    rebal_dates = _rebalance_dates(prices, config.start_date, config.end_date, config.rebalance_day_of_month)

    cash = config.initial_capital
    holdings: dict[str, float] = {}
    trades: list[Trade] = []
    rebalances: list[RebalanceSnapshot] = []

    # Trading-day loop between start and end
    mask = (prices.index >= pd.Timestamp(config.start_date)) & (prices.index <= pd.Timestamp(config.end_date))
    active_days = prices.index[mask]

    equity_curve: list[EquityPoint] = []
    regime_curve: list[RegimePoint] = []
    rebal_set = set(rebal_dates)

    regime_active = config.use_regime_filter and regime is not None and not regime.empty

    for d in active_days:
        px_row = prices.loc[d]
        trade_date = d.date()

        # Read today's regime signal (default to bull if unavailable)
        if regime_active:
            try:
                today_regime = int(regime.loc[d]) if d in regime.index else 1
            except (KeyError, ValueError):
                today_regime = 1
        else:
            today_regime = 1

        regime_curve.append(RegimePoint(date=trade_date, direction=today_regime))

        # Bear-market exit: liquidate everything at today's close
        if regime_active and today_regime == -1 and holdings:
            for symbol in list(holdings.keys()):
                price = px_row.get(symbol)
                if pd.isna(price) or price <= 0:
                    continue
                proceeds, trade = _execute_sell(
                    holdings, symbol, float(price), config.transaction_cost_rate, trade_date
                )
                cash += proceeds
                trades.append(trade)

        if d in rebal_set:
            # Skip entries during bear regime
            if regime_active and today_regime == -1:
                equity, _ = _portfolio_value(cash, holdings, px_row)
                rebalances.append(
                    RebalanceSnapshot(date=trade_date, holdings=list(holdings.keys()), equity=equity)
                )
                equity_curve.append(EquityPoint(date=trade_date, equity=equity, cash=cash, holdings_value=equity - cash))
                continue

            roc_snapshot = roc.loc[d]
            eligible_row = eligibility.loc[d] if d in eligibility.index else None
            top10 = top_n(roc_snapshot, config.top_n_hold, eligible=eligible_row)
            top5 = top_n(roc_snapshot, config.num_positions, eligible=eligible_row)

            if not holdings:
                # Initial entry: buy top N at position_dollars each
                for symbol in top5:
                    price = px_row.get(symbol)
                    if pd.isna(price) or price <= 0:
                        continue
                    flow, trade = _execute_buy(holdings, symbol, float(price), config.position_dollars, config.transaction_cost_rate, trade_date)
                    cash += flow
                    trades.append(trade)
            else:
                # FRR: sell holdings not in top 10
                to_sell = [s for s in list(holdings.keys()) if s not in top10]
                for symbol in to_sell:
                    price = px_row.get(symbol)
                    if pd.isna(price) or price <= 0:
                        # Can't price it: leave for now
                        continue
                    proceeds, trade = _execute_sell(holdings, symbol, float(price), config.transaction_cost_rate, trade_date)
                    cash += proceeds
                    trades.append(trade)

                # Buy replacements from top 5 not already held
                replacements_needed = config.num_positions - len(holdings)
                candidates = [s for s in top5 if s not in holdings]
                # If top 5 doesn't yield enough fresh names, extend with rank 6, 7...
                # (still respecting the SMA filter)
                if len(candidates) < replacements_needed:
                    extended = top_n(
                        roc_snapshot,
                        max(config.num_positions * 3, config.top_n_hold),
                        eligible=eligible_row,
                    )
                    candidates = [s for s in extended if s not in holdings][:replacements_needed]

                for symbol in candidates[:replacements_needed]:
                    price = px_row.get(symbol)
                    if pd.isna(price) or price <= 0:
                        continue
                    # Spend proportional cash — each new slot gets (available cash / slots to fill)
                    slots_left = replacements_needed - (candidates.index(symbol))
                    dollars = cash / slots_left if slots_left > 0 else cash
                    if dollars <= 0:
                        break
                    flow, trade = _execute_buy(holdings, symbol, float(price), dollars, config.transaction_cost_rate, trade_date)
                    cash += flow
                    trades.append(trade)

            equity, hv = _portfolio_value(cash, holdings, px_row)
            rebalances.append(RebalanceSnapshot(date=trade_date, holdings=list(holdings.keys()), equity=equity))

        equity, hv = _portfolio_value(cash, holdings, px_row)
        equity_curve.append(EquityPoint(date=trade_date, equity=equity, cash=cash, holdings_value=hv))

    benchmark_curve: list[EquityPoint] = []
    if benchmark is not None and not benchmark.empty:
        b = benchmark.reindex(active_days).ffill().dropna()
        if len(b) > 0:
            b0 = b.iloc[0]
            for d, v in b.items():
                eq = config.initial_capital * (v / b0)
                benchmark_curve.append(EquityPoint(date=d.date(), equity=float(eq), cash=0.0, holdings_value=float(eq)))

    return BacktestResult(
        config=config,
        equity_curve=equity_curve,
        trades=trades,
        rebalances=rebalances,
        benchmark_curve=benchmark_curve,
        regime_curve=regime_curve,
    )
