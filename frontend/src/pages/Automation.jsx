import { useState, useEffect } from 'react'
import useProviders from '../hooks/useProviders'
import useJobs from '../hooks/useJobs'
import AgentFeed from '../components/AgentFeed'
import { getSchedule } from '../api'

function fmtTime(ts) {
  if (!ts) return '—'
  const d = new Date(ts)
  return isNaN(d) ? '—' : d.toLocaleTimeString()
}

export default function Automation() {
  const { providers } = useProviders()
  const { jobs }      = useJobs()
  const [schedule, setSchedule] = useState([])

  useEffect(() => {
    let active = true
    const poll = () => getSchedule().then(r => { if (active) setSchedule(Array.isArray(r.data) ? r.data : []) }).catch(() => {})
    poll()
    const id = setInterval(poll, 5000)
    return () => { active = false; clearInterval(id) }
  }, [])

  const online    = providers.filter(p => p.status === 'online').length
  const busy      = providers.filter(p => p.status === 'busy').length
  const offline   = providers.filter(p => p.status === 'offline').length
  const completed = jobs.filter(j => j.status === 'completed').length
  const failed    = jobs.filter(j => j.status === 'failed').length
  const running   = jobs.filter(j => j.status === 'running').length

  const metrics = [
    { label: 'Online Providers',  value: online,   color: 'var(--mint)' },
    { label: 'Busy Providers',    value: busy,      color: 'var(--amber)' },
    { label: 'Offline Providers', value: offline,   color: 'var(--red)' },
    { label: 'Jobs Running',      value: running,   color: 'var(--blue)' },
    { label: 'Jobs Completed',    value: completed, color: 'var(--mint)' },
    { label: 'Jobs Failed',       value: failed,    color: 'var(--red)' },
  ]

  return (
    <div className="page">
      <div style={{ marginBottom: 28 }}>
        <h1>Automation</h1>
        <p style={{ marginTop: 6 }}>Live agent activity, scheduled jobs, and provider health</p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 16, marginBottom: 32 }}>
        {metrics.map(m => (
          <div key={m.label} className="card" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div className="label">{m.label}</div>
            <div className="stat-value" style={{ color: m.color, fontSize: '2rem' }}>{m.value}</div>
          </div>
        ))}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 360px', gap: 22 }}>
        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          <div style={{ padding: '18px 24px', borderBottom: '1px solid var(--border)', display: 'flex', alignItems: 'center', gap: 10 }}>
            <span style={{ width: 9, height: 9, borderRadius: '50%', background: 'var(--mint)', display: 'inline-block' }} className="pulse" />
            <h3>Agent Feed</h3>
          </div>
          <div style={{ overflowY: 'auto', maxHeight: 520, padding: '8px 0' }}>
            <AgentFeed maxItems={80} />
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
            <div style={{ padding: '18px 24px', borderBottom: '1px solid var(--border)' }}>
              <h3>Scheduled Queue</h3>
            </div>
            <div style={{ overflowY: 'auto', maxHeight: 220 }}>
              {schedule.length === 0
                ? <div style={{ padding: '18px 24px', color: 'var(--t3)', fontSize: '0.9rem' }}>Queue is empty</div>
                : schedule.map((item, i) => (
                  <div key={i} style={{ padding: '12px 22px', borderBottom: '1px solid var(--border)44', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <div>
                      <div style={{ fontSize: '0.9rem', color: 'var(--t1)', fontWeight: 500 }}>{item.task_type}</div>
                      <div style={{ fontSize: '0.8rem', color: 'var(--t3)', marginTop: 2 }}>{fmtTime(item.scheduled_at)}</div>
                    </div>
                    <span className={`badge ${item.status === 'pending' ? 'badge-amber' : 'badge-gray'}`}>{item.status}</span>
                  </div>
                ))
              }
            </div>
          </div>

          <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
            <div style={{ padding: '18px 24px', borderBottom: '1px solid var(--border)' }}>
              <h3>Provider Health</h3>
            </div>
            <div style={{ overflowY: 'auto', maxHeight: 260 }}>
              {providers.length === 0
                ? <div style={{ padding: '18px 24px', color: 'var(--t3)', fontSize: '0.9rem' }}>No providers</div>
                : providers.map(p => {
                  const statusColor = p.status === 'online' ? 'var(--mint)' : p.status === 'busy' ? 'var(--amber)' : 'var(--red)'
                  return (
                    <div key={p.id} style={{ padding: '12px 22px', borderBottom: '1px solid var(--border)44', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                        <span style={{ width: 9, height: 9, borderRadius: '50%', background: statusColor, display: 'inline-block', flexShrink: 0 }} />
                        <div>
                          <div style={{ fontSize: '0.9rem', color: 'var(--t1)', fontWeight: 500 }}>{p.name}</div>
                          <div style={{ fontSize: '0.8rem', color: 'var(--t3)', marginTop: 1 }}>{p.gpu_spec}</div>
                        </div>
                      </div>
                      <div style={{ textAlign: 'right' }}>
                        <div style={{ fontSize: '0.85rem', color: statusColor, fontWeight: 600, textTransform: 'capitalize' }}>{p.status}</div>
                        <div style={{ fontSize: '0.78rem', color: 'var(--t3)', marginTop: 1 }}>GPU {p.gpu_util?.toFixed(0) || 0}%</div>
                      </div>
                    </div>
                  )
                })
              }
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
