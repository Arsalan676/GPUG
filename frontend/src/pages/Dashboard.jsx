import { useState } from 'react'
import { useProviders } from '../hooks/useProviders'
import { useJobs } from '../hooks/useJobs'
import GaugeDonut from '../components/GaugeDonut'
import { ChevronDown, ChevronUp } from 'lucide-react'

function StatCard({ label, value, sub, color }) {
  return (
    <div className="card">
      <div style={{ fontSize: 10, color: 'var(--t2)', textTransform: 'uppercase', letterSpacing: '0.08em', fontWeight: 600, marginBottom: 6 }}>
        {label}
      </div>
      <div className="mono" style={{ fontSize: 26, fontWeight: 700, color: color ?? 'var(--t1)', marginBottom: 2 }}>
        {value}
      </div>
      {sub && <div style={{ fontSize: 11, color: 'var(--t2)' }}>{sub}</div>}
    </div>
  )
}

const BADGE = {
  available: 'badge badge-green',
  busy:      'badge badge-yellow',
  offline:   'badge badge-red',
}
const JOB_BADGE = {
  completed: 'badge badge-green',
  failed:    'badge badge-red',
  running:   'badge badge-blue',
  scheduled: 'badge badge-purple',
  queued:    'badge badge-yellow',
}

function ProviderRow({ provider, jobs }) {
  const [open, setOpen] = useState(false)
  const pjobs    = jobs.filter(j => j.current_provider_id === provider.id)
  const completed = pjobs.filter(j => j.status === 'completed').length
  const failed    = pjobs.filter(j => j.status === 'failed').length

  return (
    <div className="card" style={{ marginBottom: 8 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        {/* Name + spec */}
        <div style={{ minWidth: 160 }}>
          <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 2 }}>{provider.name}</div>
          <div className="mono" style={{ fontSize: 10, color: 'var(--t2)' }}>{provider.gpu_spec}</div>
        </div>

        {/* Status */}
        <span className={BADGE[provider.status] ?? 'badge badge-blue'}>{provider.status}</span>

        {/* Gauges */}
        <div style={{ display: 'flex', gap: 16, marginLeft: 'auto' }}>
          <GaugeDonut value={provider.cpu_usage}     label="CPU" />
          <GaugeDonut value={provider.memory_usage}  label="MEM" />
          <GaugeDonut value={provider.storage_usage} label="DSK" />
        </div>

        {/* Price */}
        <div style={{ textAlign: 'right', minWidth: 80 }}>
          <div className="mono" style={{ fontSize: 14, fontWeight: 600, color: 'var(--mint)' }}>
            ${provider.price?.toFixed(4)}
          </div>
          <div style={{ fontSize: 10, color: 'var(--t2)' }}>/hr</div>
        </div>

        {/* Reliability */}
        <div style={{ textAlign: 'right', minWidth: 60 }}>
          <div className="mono" style={{ fontSize: 13, fontWeight: 600, color: 'var(--mint)' }}>
            {((provider.reliability_score ?? 0) * 100).toFixed(0)}%
          </div>
          <div style={{ fontSize: 10, color: 'var(--t2)' }}>reliable</div>
        </div>

        {/* Credits */}
        <div style={{ textAlign: 'right', minWidth: 70 }}>
          <div className="mono" style={{ fontSize: 13, fontWeight: 600, color: 'var(--amber)' }}>
            ${(provider.credits ?? 0).toFixed(2)}
          </div>
          <div style={{ fontSize: 10, color: 'var(--t2)' }}>credits</div>
        </div>

        <button
          className="btn btn-ghost"
          style={{ padding: '4px 8px', marginLeft: 4 }}
          onClick={() => setOpen(v => !v)}
        >
          {open ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        </button>
      </div>

      {open && (
        <>
          <div className="divider" />
          <div style={{ fontSize: 12, color: 'var(--t2)', marginBottom: 10 }}>
            {pjobs.length} total jobs · <span style={{ color: 'var(--mint)' }}>{completed} completed</span>
            {' · '}<span style={{ color: 'var(--red)' }}>{failed} failed</span>
          </div>
          {pjobs.length === 0 ? (
            <div style={{ fontSize: 12, color: 'var(--t2)' }}>No jobs assigned yet.</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4, maxHeight: 200, overflowY: 'auto' }}>
              {[...pjobs].sort((a,b) => new Date(b.created_at)-new Date(a.created_at)).map(job => (
                <div key={job.id} style={{
                  display: 'flex', alignItems: 'center', gap: 10,
                  background: 'var(--surface)', borderRadius: 6, padding: '7px 10px',
                }}>
                  <span className="mono" style={{ fontSize: 11, color: 'var(--t2)' }}>#{job.id}</span>
                  <span style={{ fontSize: 12 }}>{job.task_type ?? '—'}</span>
                  <span className={JOB_BADGE[job.status] ?? 'badge badge-yellow'} style={{ marginLeft: 'auto' }}>
                    {job.status}
                  </span>
                  <span className="mono" style={{ fontSize: 10, color: 'var(--t2)' }}>
                    {new Date(job.created_at).toLocaleTimeString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  )
}

export default function Dashboard() {
  const { providers, loading } = useProviders()
  const { jobs }               = useJobs()

  const available  = providers.filter(p => p.status === 'available').length
  const busy       = providers.filter(p => p.status === 'busy').length
  const offline    = providers.filter(p => p.status === 'offline').length
  const totalCreds = providers.reduce((s, p) => s + (p.credits ?? 0), 0)
  const running    = jobs.filter(j => j.status === 'running').length
  const completed  = jobs.filter(j => j.status === 'completed').length

  return (
    <div className="page">
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 12, marginBottom: 24 }}>
        <StatCard label="Active Providers" value={available}
          sub={`${busy} busy · ${offline} offline`} color="var(--mint)" />
        <StatCard label="Running Jobs" value={running}
          sub={`${completed} completed total`} color="var(--blue)" />
        <StatCard label="Total Credits" value={`$${totalCreds.toFixed(2)}`}
          sub="across all providers" color="var(--amber)" />
        <StatCard label="Fleet Size" value={providers.length}
          sub="registered providers" />
      </div>

      <div style={{ fontSize: 11, color: 'var(--t2)', textTransform: 'uppercase', letterSpacing: '0.08em', fontWeight: 600, marginBottom: 12 }}>
        Provider Fleet
      </div>

      {loading && [...Array(3)].map((_, i) => (
        <div key={i} style={{ height: 80, background: 'var(--card)', borderRadius: 10, marginBottom: 8, opacity: 0.5 }} />
      ))}

      {!loading && providers.length === 0 && (
        <div className="card" style={{ textAlign: 'center', padding: 48, color: 'var(--t2)' }}>
          No providers registered yet.
        </div>
      )}

      {!loading && providers.map(p => (
        <ProviderRow key={p.id} provider={p} jobs={jobs} />
      ))}
    </div>
  )
}
