import type { Summary } from '../data'

export default function RiskChart({ distribution }: { distribution: Summary['distribution'] }) {
  const risks = ['high', 'medium', 'low'] as const
  const total = risks.reduce((n, risk) => n + distribution[risk], 0)
  let cursor = 0
  const segments = risks.map((risk) => {
    const width = total ? (distribution[risk] / total) * 300 : 0
    const x = cursor
    cursor += width
    return { risk, width, x }
  })
  return (
    <div className="risk-chart v4-risk-chart">
      <svg viewBox="0 0 300 14" width="100%" height="14" preserveAspectRatio="none" aria-hidden="true">
        <rect width="300" height="14" rx="4" className="risk-track" />
        {segments.map(({ risk, width, x }) => <rect key={risk} x={x} width={width} height="14" className={`chart-${risk}`} />)}
      </svg>
      <ul>{risks.map((risk) => <li key={risk}><span><i className={`risk-dot risk-${risk}`} />{risk} risk</span><b>{distribution[risk]}</b><small>{total ? Math.round(distribution[risk] / total * 100) : 0}%</small></li>)}</ul>
    </div>
  )
}
