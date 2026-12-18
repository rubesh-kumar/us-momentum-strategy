import { useEffect, useState } from 'react'
import { api, type CurrentSignal } from '../lib/api'

export function RankingsPanel() {
  const [signal, setSignal] = useState<CurrentSignal | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function load() {
    setBusy(true)
    setErr(null)
    try {
      setSignal(await api.currentSignal(50))
    } catch (e) {
      setErr(String(e))
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  return (
    <section className="card">
      <div className="row between">
        <h2>Current Rankings</h2>
        <button onClick={load} disabled={busy}>
          {busy ? 'Loading…' : 'Refresh'}
        </button>
      </div>

      {err && <p className="err">{err}</p>}

      {signal && (
        <>
          <div className="regime-banner">
            <span className={`pill ${signal.regime === 'bear' ? 'err' : signal.regime === 'bull' ? 'ok' : ''}`}>
              Market regime: {signal.regime.toUpperCase()}
            </span>
            <span className="muted">
              as of {signal.as_of} · {signal.regime_source}
            </span>
          </div>

          <div className="grid">
            <div><span className="k">Universe</span><span className="v">{signal.universe_size}</span></div>
            <div><span className="k">Ranked (has 6mo ROC)</span><span className="v">{signal.ranked_count}</span></div>
            <div><span className="k">Above 220 SMA</span><span className="v">{signal.eligible_count}</span></div>
            <div><span className="k">Picks today</span><span className="v mono">{signal.picks.join(', ') || '—'}</span></div>
          </div>

          {signal.regime === 'bear' && (
            <p className="info">
              Market is in bear regime — the strategy would currently sit in cash and <em>not</em> enter these picks.
              The ranking below shows what it <em>would</em> buy on the next 20th <em>if</em> the regime flips to bull.
            </p>
          )}

          <h3>Top {signal.top_rankings.length} eligible stocks (ranked by 6-month ROC)</h3>
          <div className="scroll">
            <table className="metrics-table rank-table">
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Symbol</th>
                  <th>Sector</th>
                  <th style={{ textAlign: 'right' }}>6-mo ROC</th>
                  <th style={{ textAlign: 'right' }}>Price</th>
                  <th style={{ textAlign: 'right' }}>220 SMA</th>
                </tr>
              </thead>
              <tbody>
                {signal.top_rankings.map((s) => {
                  const tier =
                    s.rank <= 5 ? 'tier-top5' : s.rank <= 10 ? 'tier-top10' : 'tier-rest'
                  return (
                    <tr key={s.symbol} className={tier}>
                      <td className="mono rank-cell">{s.rank}</td>
                      <td className="mono sym">{s.symbol}</td>
                      <td>{s.sector ?? '—'}</td>
                      <td className="mono" style={{ textAlign: 'right' }}>
                        {(s.roc_6mo * 100).toFixed(2)}%
                      </td>
                      <td className="mono" style={{ textAlign: 'right' }}>
                        ${s.price.toFixed(2)}
                      </td>
                      <td className="mono" style={{ textAlign: 'right' }}>
                        {s.sma_220 != null ? `$${s.sma_220.toFixed(2)}` : '—'}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <div className="legend">
            <span className="chip tier-top5">Top 5 — Buy</span>
            <span className="chip tier-top10">Rank 6–10 — Hold threshold</span>
            <span className="chip tier-rest">Rank 11+ — Replacement pool</span>
          </div>
        </>
      )}
    </section>
  )
}
