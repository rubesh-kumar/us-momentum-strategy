import { useEffect, useState } from 'react'
import { BacktestPanel } from './components/BacktestPanel'
import { DataPanel } from './components/DataPanel'
import { RankingsPanel } from './components/RankingsPanel'
import { api, type Health } from './lib/api'
import './App.css'

type Tab = 'backtest' | 'rankings'

function App() {
  const [tab, setTab] = useState<Tab>('backtest')
  const [health, setHealth] = useState<Health | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.health().then(setHealth).catch((e) => setError(String(e)))
  }, [])

  return (
    <div className="app">
      <header>
        <h1>US Momentum Strategy</h1>
        <p className="subtitle">S&amp;P 500 — 6-month ROC, top 5, monthly 20th rebalance, FRR rotation</p>
        {health && <span className="pill ok">Backend {health.version}</span>}
        {error && <span className="pill err">{error}</span>}
      </header>

      <nav className="tabs">
        <button
          className={tab === 'backtest' ? 'tab active' : 'tab'}
          onClick={() => setTab('backtest')}
        >
          Backtest
        </button>
        <button
          className={tab === 'rankings' ? 'tab active' : 'tab'}
          onClick={() => setTab('rankings')}
        >
          Current Rankings
        </button>
      </nav>

      {tab === 'backtest' && (
        <>
          <DataPanel />
          <BacktestPanel />
        </>
      )}
      {tab === 'rankings' && <RankingsPanel />}
    </div>
  )
}

export default App
