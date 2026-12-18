import { useState } from 'react'
import { api, type BacktestResult } from '../lib/api'
import { EquityChart } from './EquityChart'
import { MetricsTable } from './MetricsTable'

export function BacktestPanel() {
  const [startDate, setStartDate] = useState('2022-01-01')
  const [useRegime, setUseRegime] = useState(true)
  const [useSma, setUseSma] = useState(true)
  const [result, setResult] = useState<BacktestResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  async function onRun() {
    setBusy(true)
    setErr(null)
    try {
      const r = await api.runBacktest({
        start_date: startDate,
        use_regime_filter: useRegime,
        use_sma_filter: useSma,
      })
      setResult(r)
    } catch (e) {
      setErr(String(e))
    } finally {
      setBusy(false)
    }
  }

  const bearCount = result?.regime_segments.filter((s) => s.regime === 'bear').length ?? 0

  return (
    <section className="card">
      <h2>Backtest</h2>
      <div className="row">
        <label>
          Start date{' '}
          <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
        </label>
        <label className="toggle">
          <input type="checkbox" checked={useRegime} onChange={(e) => setUseRegime(e.target.checked)} />
          Bear-market filter (SuperTrend ATR=1, mult=2.5 on weekly SPY)
        </label>
        <label className="toggle">
          <input type="checkbox" checked={useSma} onChange={(e) => setUseSma(e.target.checked)} />
          Trend filter (price &gt; 220-day SMA)
        </label>
        <button onClick={onRun} disabled={busy}>
          {busy ? 'Running…' : 'Run backtest'}
        </button>
      </div>
      {err && <p className="err">{err}</p>}

      {result && (
        <div className="result">
          {result.regime_filter_applied && (
            <div className="regime-banner">
              <span className={`pill ${result.current_regime === 'bear' ? 'err' : 'ok'}`}>
                Current regime: {result.current_regime.toUpperCase()}
              </span>
              <span className="muted">{bearCount} bear period{bearCount === 1 ? '' : 's'} detected in backtest</span>
            </div>
          )}
          <EquityChart
            strategy={result.equity_curve}
            benchmark={result.benchmark_curve}
            regimeSegments={result.regime_segments}
          />
          <MetricsTable strategy={result.strategy_metrics} benchmark={result.benchmark_metrics} />

          {result.regime_filter_applied && result.regime_segments.filter((s) => s.regime === 'bear').length > 0 && (
            <>
              <h3>Bear periods ({bearCount})</h3>
              <div className="scroll">
                <table className="metrics-table">
                  <thead>
                    <tr>
                      <th>Start</th>
                      <th>End</th>
                      <th>Days</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.regime_segments
                      .filter((s) => s.regime === 'bear')
                      .map((s, i) => {
                        const days = Math.round(
                          (new Date(s.end).getTime() - new Date(s.start).getTime()) / 86400000,
                        )
                        return (
                          <tr key={i}>
                            <td className="mono">{s.start}</td>
                            <td className="mono">{s.end}</td>
                            <td className="mono">{days}</td>
                          </tr>
                        )
                      })}
                  </tbody>
                </table>
              </div>
            </>
          )}

          <h3>Rebalances ({result.rebalances.length})</h3>
          <div className="scroll">
            <table className="metrics-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Equity</th>
                  <th>Holdings</th>
                </tr>
              </thead>
              <tbody>
                {result.rebalances.map((r) => (
                  <tr key={r.date}>
                    <td className="mono">{r.date}</td>
                    <td className="mono">${r.equity.toFixed(2)}</td>
                    <td className="mono">{r.holdings.length ? r.holdings.join(', ') : '— (cash)'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <h3>Trades ({result.trades.length})</h3>
          <div className="scroll">
            <table className="metrics-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Symbol</th>
                  <th>Side</th>
                  <th>Price</th>
                  <th>Shares</th>
                  <th>Cash flow</th>
                  <th>Cost</th>
                </tr>
              </thead>
              <tbody>
                {result.trades.map((t, i) => (
                  <tr key={i}>
                    <td className="mono">{t.date}</td>
                    <td className="mono">{t.symbol}</td>
                    <td className={t.side === 'buy' ? 'buy' : 'sell'}>{t.side}</td>
                    <td className="mono">${t.price.toFixed(2)}</td>
                    <td className="mono">{t.shares.toFixed(4)}</td>
                    <td className="mono">${t.cash_flow.toFixed(2)}</td>
                    <td className="mono">${t.cost.toFixed(4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <details className="notes">
            <summary>Assumptions &amp; notes</summary>
            <ul>
              {result.notes.map((n, i) => (
                <li key={i}>{n}</li>
              ))}
            </ul>
          </details>
        </div>
      )}
    </section>
  )
}
