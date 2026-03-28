import { useState, useEffect } from 'react'
import { getJobBid } from '../api'
import { Zap, DollarSign, ShieldCheck, Gavel } from 'lucide-react'

const agents = [
  { key: 'speed',       label: 'Speed Agent',       icon: Zap,         color: 'var(--blue)'   },
  { key: 'cost',        label: 'Cost Agent',        icon: DollarSign,  color: 'var(--mint)'   },
  { key: 'reliability', label: 'Reliability Agent', icon: ShieldCheck, color: 'var(--purple)'  },
  { key: 'arbiter',     label: 'Arbiter',           icon: Gavel,       color: 'var(--amber)'  },
]

export default function BidPanel({ jobId }) {
  const [bid, setBid]         = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!jobId) return
    setLoading(true)
    getJobBid(jobId)
      .then(({ data }) => setBid(data))
      .catch(() => setBid(null))
      .finally(() => setLoading(false))
  }, [jobId])

  if (loading) return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      {agents.map(a => (
        <div key={a.key} style={{ height: 64, background: 'var(--surface)', borderRadius: 8, opacity: 0.6 }} />
      ))}
    </div>
  )

  if (!bid) return (
    <div style={{ color: 'var(--t2)', fontSize: 13, textAlign: 'center', padding: 24 }}>
      No bid data available for this job.
    </div>
  )

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      {agents.map(({ key, label, icon: Icon, color }) => {
        const entry  = bid[key]
        const pick   = entry?.provider_id
        const reason = entry?.reason

        return (
          <div key={key} style={{
            background: 'var(--surface)',
            border: '1px solid var(--border)',
            borderRadius: 8,
            padding: '12px 14px',
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: reason ? 6 : 0 }}>
              <Icon size={13} color={color} />
              <span style={{ fontSize: 11, fontWeight: 600, color, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                {label}
              </span>
              {pick != null && (
                <span className="badge badge-blue mono" style={{ marginLeft: 'auto', fontSize: 10 }}>
                  Provider #{pick}
                </span>
              )}
            </div>
            {reason && (
              <p style={{ fontSize: 12, color: 'var(--t2)', lineHeight: 1.5 }}>{reason}</p>
            )}
          </div>
        )
      })}
    </div>
  )
}
