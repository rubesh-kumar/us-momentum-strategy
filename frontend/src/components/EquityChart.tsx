import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { EquityPoint, RegimeSegment } from '../lib/api'

export function EquityChart({
  strategy,
  benchmark,
  regimeSegments = [],
}: {
  strategy: EquityPoint[]
  benchmark: EquityPoint[]
  regimeSegments?: RegimeSegment[]
}) {
  const bmByDate = new Map(benchmark.map((p) => [p.date, p.equity]))
  const data = strategy.map((p) => ({
    date: p.date,
    strategy: p.equity,
    benchmark: bmByDate.get(p.date),
  }))

  const bearSegments = regimeSegments.filter((s) => s.regime === 'bear')

  return (
    <div style={{ width: '100%', height: 340 }}>
      <ResponsiveContainer>
        <LineChart data={data} margin={{ top: 10, right: 20, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="#2a2a2a" strokeDasharray="3 3" />
          <XAxis dataKey="date" stroke="#9aa0a6" minTickGap={60} />
          <YAxis stroke="#9aa0a6" domain={['auto', 'auto']} tickFormatter={(v) => `$${v.toFixed(0)}`} />
          {bearSegments.map((seg, i) => (
            <ReferenceArea
              key={i}
              x1={seg.start}
              x2={seg.end}
              fill="#f87171"
              fillOpacity={0.08}
              stroke="none"
              ifOverflow="visible"
            />
          ))}
          <Tooltip
            contentStyle={{ background: '#111', border: '1px solid #2a2a2a', borderRadius: 6, color: '#e6e6e6' }}
            formatter={(v) => (typeof v === 'number' ? `$${v.toFixed(2)}` : String(v))}
          />
          <Legend />
          <Line type="monotone" dataKey="strategy" stroke="#4ade80" dot={false} strokeWidth={2} name="Momentum Strategy" />
          <Line type="monotone" dataKey="benchmark" stroke="#60a5fa" dot={false} strokeWidth={2} name="SPY" />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
