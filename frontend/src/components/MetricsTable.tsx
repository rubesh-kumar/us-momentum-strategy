import type { Metrics } from '../lib/api'

const pct = (n: number) => `${(n * 100).toFixed(2)}%`
const num = (n: number) => n.toFixed(2)
const money = (n: number) => `$${n.toFixed(2)}`

type Row = { label: string; strat: string; bench: string }

export function MetricsTable({ strategy, benchmark }: { strategy: Metrics; benchmark: Metrics }) {
  const rows: Row[] = [
    { label: 'Final equity', strat: money(strategy.final_equity), bench: money(benchmark.final_equity) },
    { label: 'Total return', strat: pct(strategy.total_return), bench: pct(benchmark.total_return) },
    { label: 'CAGR', strat: pct(strategy.cagr), bench: pct(benchmark.cagr) },
    { label: 'Sharpe', strat: num(strategy.sharpe), bench: num(benchmark.sharpe) },
    { label: 'Sortino', strat: num(strategy.sortino), bench: num(benchmark.sortino) },
    { label: 'Max drawdown', strat: pct(strategy.max_drawdown), bench: pct(benchmark.max_drawdown) },
    { label: 'Calmar', strat: num(strategy.calmar), bench: num(benchmark.calmar) },
    { label: 'Win rate (daily)', strat: pct(strategy.win_rate), bench: pct(benchmark.win_rate) },
    { label: 'Volatility (ann.)', strat: pct(strategy.volatility_annualized), bench: pct(benchmark.volatility_annualized) },
    { label: 'Best day', strat: pct(strategy.best_day), bench: pct(benchmark.best_day) },
    { label: 'Worst day', strat: pct(strategy.worst_day), bench: pct(benchmark.worst_day) },
  ]

  return (
    <table className="metrics-table">
      <thead>
        <tr>
          <th>Metric</th>
          <th>Strategy</th>
          <th>SPY</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.label}>
            <td>{r.label}</td>
            <td className="mono">{r.strat}</td>
            <td className="mono">{r.bench}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
