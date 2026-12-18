import { useEffect, useState } from 'react'
import { api, type DataStatus, type FetchJob } from '../lib/api'

export function DataPanel() {
  const [status, setStatus] = useState<DataStatus | null>(null)
  const [jobs, setJobs] = useState<FetchJob[]>([])
  const [busy, setBusy] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  async function refresh() {
    try {
      const [s, j] = await Promise.all([api.dataStatus(), api.listJobs()])
      setStatus(s)
      setJobs(j)
    } catch (e) {
      setErr(String(e))
    }
  }

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, 4000)
    return () => clearInterval(id)
  }, [])

  async function onUniverse() {
    setBusy('universe')
    setErr(null)
    try {
      await api.refreshUniverse()
      await refresh()
    } catch (e) {
      setErr(String(e))
    } finally {
      setBusy(null)
    }
  }

  async function onFetchPrices() {
    setBusy('prices')
    setErr(null)
    try {
      await api.fetchPrices('2021-06-01')
      await refresh()
    } catch (e) {
      setErr(String(e))
    } finally {
      setBusy(null)
    }
  }

  const runningJob = jobs.find((j) => j.status === 'running')

  return (
    <section className="card">
      <h2>Data</h2>
      {status && (
        <div className="grid">
          <div><span className="k">Universe</span><span className="v">{status.universe_count}</span></div>
          <div><span className="k">Price bars</span><span className="v">{status.price_bars_count.toLocaleString()}</span></div>
          <div><span className="k">Earliest</span><span className="v">{status.earliest_bar ?? '—'}</span></div>
          <div><span className="k">Latest</span><span className="v">{status.latest_bar ?? '—'}</span></div>
        </div>
      )}
      <div className="row">
        <button onClick={onUniverse} disabled={busy !== null}>
          {busy === 'universe' ? 'Fetching…' : 'Refresh S&P 500 universe'}
        </button>
        <button onClick={onFetchPrices} disabled={busy !== null || !!runningJob}>
          {busy === 'prices' ? 'Starting…' : runningJob ? 'Fetch in progress…' : 'Fetch prices (since Jun 2021)'}
        </button>
      </div>
      {runningJob && (
        <p className="info">Price fetch running — job #{runningJob.id}, started {new Date(runningJob.started_at).toLocaleTimeString()}</p>
      )}
      {jobs[0] && jobs[0].status !== 'running' && (
        <p className="info">
          Last job #{jobs[0].id}: {jobs[0].status}
          {jobs[0].message ? ` — ${jobs[0].message}` : ''}
        </p>
      )}
      {err && <p className="err">{err}</p>}
    </section>
  )
}
