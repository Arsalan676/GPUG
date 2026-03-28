import { useState, useEffect } from 'react'
import { getJobBids } from '../api'

export default function BidPanel({ jobId }) {
  const [bids, setBids] = useState(null)
  const [err, setErr]   = useState(null)

  useEffect(() => {
    if (!jobId) return
    getJobBids(jobId)
      .then(r => setBids(r.data))
      .catch(() => setErr('Could not load bids'))
  }, [jobId])

  if (!jobId) return <div style={{ color: 'var(--t3)', padding: 24 }}>Select a job to see bids</div>
  if (err)    return <div className="alert alert-error">{err}</div>
  if (!bids)  return <div style={{ color: 'var(--t3)', padding: 24 }}>Loading bids…</div>

  const agents = [
    { key: 'speed',       label: 'Speed Agent',       color: 'var(--blue)' },
    { key: 'cost',        label: 'Cost Agent',        color: 'var(--mint)' },
    { key: 'reliability', label: 'Reliability Agent', color: 'var(--purple)' },
    { key: 'arbiter',     label: 'Arbiter',           color: 'var(--amber)' },
  ]

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <h3 style={{ marginBottom: 4 }}>Bid Transparency</h3>
      {agents.map(({ key, label, color }) => {
        const pick = bids[key]
        if (!pick) return null
        return (
          <div key={key} className="card" style={{ borderLeft: `3px solid ${color}`, padding: '16px 20px' }}>
            <div style={{ fontWeight: 600, fontSize: '0.92rem', color, marginBottom: 8 }}>{label}</div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px 20px', fontSize: '0.9rem' }}>
              {pick.provider_id && (
                <>
                  <span style={{ color: 'var(--t3)' }}>Provider</span>
                  <span style={{ color: 'var(--t1)', fontWeight: 500 }}>{pick.provider_id}</span>
                </>
              )}
              {pick.reason && (
                <>
                  <span style={{ color: 'var(--t3)' }}>Reason</span>
                  <span style={{ color: 'var(--t2)' }}>{pick.reason}</span>
                </>
              )}
              {pick.score != null && (
                <>
                  <span style={{ color: 'var(--t3)' }}>Score</span>
                  <span style={{ color: 'var(--t1)' }}>{Number(pick.score).toFixed(3)}</span>
                </>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
