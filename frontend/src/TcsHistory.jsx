import { useEffect, useState } from 'react'
import './TcsHistory.css'

const labels = {
  revenue_growth_pct: 'Revenue growth',
  adjusted_pat_growth_pct: 'Adjusted profit growth',
  adjusted_ebit_margin_change_pp: 'Adjusted EBIT margin change',
}

function valueText(feature, value) {
  return value.toFixed(2) + (feature.endsWith('_pp') ? ' pp' : '%')
}

export default function TcsHistory({ apiBase }) {
  const [report, setReport] = useState(null)
  const [year, setYear] = useState(null)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      try {
        const res = await fetch(apiBase + '/api/anomalies/tcs', { signal: controller.signal })
        const data = await res.json()
        if (!res.ok || !data.results?.length) {
          throw new Error(typeof data.detail === 'string' ? data.detail : 'No TCS scores available.')
        }
        if (!controller.signal.aborted) setReport(data)
      } catch (err) {
        if (!controller.signal.aborted) setError(err.message)
      }
    }
    load()
    return () => controller.abort()
  }, [apiBase, attempt])

  if (error) return (
    <section className="panel tcs" role="alert">
      <h3>TCS history unavailable</h3><p>{error}</p>
      <button onClick={() => { setError(''); setAttempt(n => n + 1) }}>Retry</button>
    </section>
  )
  if (!report) return <section className="panel tcs" role="status">Loading TCS history…</section>

  const rows = [...report.results].sort((a, b) => a.financial_year - b.financial_year)
  const selected = rows.find(r => r.financial_year === year) ?? report.results[0]
  const ceiling = Math.ceil(Math.max(report.review_threshold, ...rows.map(r => r.anomaly_score)) * 10) / 10
  const width = score => (score / ceiling * 100) + '%'
  return (
    <section className="panel tcs" aria-label="TCS historical comparison">
      <strong className="tcs-tag">TCS · CONSOLIDATED · FY{rows[0].financial_year}–{rows.at(-1).financial_year}</strong>
      <h2>{report.review_count} of {rows.length} years flagged for review</h2>
      <p>Based on the saved TCS history, independent of your uploaded report. Select a year to see what affected its score.</p>
      <div className="tcs-grid">
        <div>
          <h3>Isolation Forest scores</h3>
          <p>Review above {report.review_threshold.toFixed(2)} · Higher scores are more unusual.</p>
          {rows.map(row => (
            <button key={row.financial_year} className="tcs-row"
              aria-pressed={selected.financial_year === row.financial_year}
              onClick={() => setYear(row.financial_year)}>
              <span>FY{row.financial_year}</span>
              <span className="tcs-track" aria-hidden="true">
                <span style={{ width: width(row.anomaly_score), background: row.status === 'review' ? '#c5751a' : '#4268e8' }} />
                <i style={{ left: width(report.review_threshold) }} />
              </span>
              <b>{row.anomaly_score.toFixed(4)}</b>
              <span>{row.status === 'review' ? 'Review' : '—'}</span>
            </button>
          ))}
        </div>
        <div className="tcs-detail" aria-live="polite">
          <h3>FY{selected.financial_year} · {selected.status === 'review' ? 'Review' : 'Unflagged'}</h3>
          <p>{selected.explanation}</p>
          {selected.features.map(f => (
            <div className="tcs-feature" key={f.feature}>
              <div><strong>{labels[f.feature]}</strong>
                <small>{valueText(f.feature, f.value)} · Median {valueText(f.feature, f.median)}</small>
              </div>
              <b>{f.contribution > 0 ? '+' : ''}{f.contribution.toFixed(4)}</b>
            </div>
          ))}
          <p>Shapley contributions raise or lower the mean score of {report.reference_mean_score.toFixed(4)}. The medians provide context. Margin changes use percentage points (pp).</p>
        </div>
      </div>
      <p>{report.limitation}</p>
    </section>
  )
}
