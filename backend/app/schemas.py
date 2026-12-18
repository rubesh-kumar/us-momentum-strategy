from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class StockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    name: str | None = None
    sector: str | None = None
    industry: str | None = None


class PriceBarOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: date
    open: float
    high: float
    low: float
    close: float
    adj_close: float
    volume: int


class FetchJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    started_at: datetime
    finished_at: datetime | None
    status: str
    symbols_count: int
    message: str | None


class HealthOut(BaseModel):
    status: str
    version: str


class DataStatusOut(BaseModel):
    universe_count: int
    price_bars_count: int
    earliest_bar: date | None
    latest_bar: date | None
    last_fetch: datetime | None


class BacktestRequest(BaseModel):
    start_date: date = date(2022, 1, 1)
    end_date: date | None = None
    initial_capital: float = 250.0
    num_positions: int = 5
    position_dollars: float = 50.0
    top_n_hold: int = 10
    transaction_cost_bps: float = 25.0  # 0.25%
    use_regime_filter: bool = True
    regime_atr_period: int = 1
    regime_multiplier: float = 2.5
    use_sma_filter: bool = True
    sma_window: int = 220


class EquityPointOut(BaseModel):
    date: date
    equity: float


class TradeOut(BaseModel):
    date: date
    symbol: str
    side: str
    price: float
    shares: float
    cash_flow: float
    cost: float


class RebalanceOut(BaseModel):
    date: date
    holdings: list[str]
    equity: float


class RegimePointOut(BaseModel):
    date: date
    direction: int  # +1 bull, -1 bear


class RegimeSegmentOut(BaseModel):
    start: date
    end: date
    regime: str  # "bull" | "bear"


class MetricsOut(BaseModel):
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


class RankedStockOut(BaseModel):
    rank: int
    symbol: str
    name: str | None
    sector: str | None
    roc_6mo: float
    price: float
    sma_220: float | None
    above_sma: bool


class CurrentSignalOut(BaseModel):
    as_of: date
    regime: str  # "bull" | "bear" | "unknown"
    regime_source: str
    universe_size: int
    ranked_count: int
    eligible_count: int
    picks: list[str]  # the 5 we'd hold today (if in bull)
    top_rankings: list[RankedStockOut]


class BacktestResultOut(BaseModel):
    run_id: int
    start_date: date
    end_date: date
    strategy_metrics: MetricsOut
    benchmark_metrics: MetricsOut
    equity_curve: list[EquityPointOut]
    benchmark_curve: list[EquityPointOut]
    trades: list[TradeOut]
    rebalances: list[RebalanceOut]
    regime_segments: list[RegimeSegmentOut]
    regime_filter_applied: bool
    current_regime: str  # "bull" | "bear" | "unknown"
    notes: list[str]
