export type Health = { status: string; version: string }

export type Stock = {
  id: number
  symbol: string
  name: string | null
  sector: string | null
  industry: string | null
}

export type DataStatus = {
  universe_count: number
  price_bars_count: number
  earliest_bar: string | null
  latest_bar: string | null
  last_fetch: string | null
}

export type FetchJob = {
  id: number
  started_at: string
  finished_at: string | null
  status: string
  symbols_count: number
  message: string | null
}

export type Metrics = {
  final_equity: number
  total_return: number
  cagr: number
  sharpe: number
  sortino: number
  max_drawdown: number
  calmar: number
  win_rate: number
  best_day: number
  worst_day: number
  volatility_annualized: number
}

export type EquityPoint = { date: string; equity: number }
export type Trade = {
  date: string
  symbol: string
  side: 'buy' | 'sell'
  price: number
  shares: number
  cash_flow: number
  cost: number
}
export type Rebalance = { date: string; holdings: string[]; equity: number }
export type RegimeSegment = { start: string; end: string; regime: 'bull' | 'bear' }

export type BacktestResult = {
  run_id: number
  start_date: string
  end_date: string
  strategy_metrics: Metrics
  benchmark_metrics: Metrics
  equity_curve: EquityPoint[]
  benchmark_curve: EquityPoint[]
  trades: Trade[]
  rebalances: Rebalance[]
  regime_segments: RegimeSegment[]
  regime_filter_applied: boolean
  current_regime: 'bull' | 'bear' | 'unknown'
  notes: string[]
}

export type BacktestRequest = {
  start_date?: string
  end_date?: string | null
  initial_capital?: number
  num_positions?: number
  position_dollars?: number
  top_n_hold?: number
  transaction_cost_bps?: number
  use_regime_filter?: boolean
  regime_atr_period?: number
  regime_multiplier?: number
  use_sma_filter?: boolean
  sma_window?: number
}

const API_BASE = import.meta.env.VITE_API_BASE_URL || ''

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText)
    throw new Error(`${res.status}: ${text}`)
  }
  return res.json() as Promise<T>
}

export type RankedStock = {
  rank: number
  symbol: string
  name: string | null
  sector: string | null
  roc_6mo: number
  price: number
  sma_220: number | null
  above_sma: boolean
}

export type CurrentSignal = {
  as_of: string
  regime: 'bull' | 'bear' | 'unknown'
  regime_source: string
  universe_size: number
  ranked_count: number
  eligible_count: number
  picks: string[]
  top_rankings: RankedStock[]
}

export const api = {
  health: () => request<Health>('/api/health'),
  stocks: () => request<Stock[]>('/api/stocks'),
  dataStatus: () => request<DataStatus>('/api/data/status'),
  refreshUniverse: () =>
    request<{ total: number; newly_added: number }>('/api/data/universe', { method: 'POST' }),
  fetchPrices: (start?: string) =>
    request<{ status: string }>(`/api/data/prices/fetch${start ? `?start=${start}` : ''}`, {
      method: 'POST',
    }),
  listJobs: () => request<FetchJob[]>('/api/data/jobs'),
  runBacktest: (req: BacktestRequest) =>
    request<BacktestResult>('/api/backtest/run', {
      method: 'POST',
      body: JSON.stringify(req),
    }),
  currentSignal: (limit = 50) =>
    request<CurrentSignal>(`/api/signal/current?limit=${limit}`),
}
