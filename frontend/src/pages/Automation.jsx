import { useJobs } from '../hooks/useJobs'
import { useProviders } from '../hooks/useProviders'
import AgentFeed from '../components/AgentFeed'
import { Clock, CheckCircle, XCircle, Loader2, Zap, Calendar, DollarSign, AlertTriangle } from 'lucide-react'

function MetricPill({ icon: Icon, label, value, color }) {
  return (
    <div className="card" style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
      <div style={{
        width: 34, height: 34, borderRadius: 8,
        background: 'var(--surface)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        color: color ?? 'var(--t1)',
      }}>
        <Icon size={15} />
      </div>
      <div>
        <div style={{ fontSize: 10, color: 'var(--t2)', textTransform: 'uppercase', letterSpacing: '0.08em', fontWeight: 600 }}>
          {label}
        </div>
        <div className="mono" style={{ fontSize: 22, fontWeight: 700, color: color ?? 'var(--t1)', lineHeight: 1.2 }}>
          {value}
        </div>
      </div>
    </div>
  )
}

function ScheduleQueue({ jobs }) {
  const scheduled = jobs
    .filter(j => j.status === 'scheduled' && j.scheduled_for)
    .sort((a, b) => new Date(a.scheduled_for) - new Date(b.scheduled_for))

  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <span style={{ fontWeight: 600, fontSize: 13 }}>Schedule Queue</span>
        {scheduled.length > 0 && (
          <span className="badge badge-purple">{scheduled.length}</span>
        )}
      </div>

      {scheduled.length === 0 ? (
        <div style={{ color: 'var(--t2)', fontSize: 12, textAlign: 'center', padding: '16px 0' }}>
          No jobs scheduled.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {scheduled.map(job => {
            const eta  = new Date(job.scheduled_for) - new Date()
            const mins = Math.max(0, Math.round(eta / 60000))
            return (
              <div key={job.id} style={{
                display: 'flex', alignItems: 'center', gap: 10,
                background: 'var(--surface)', borderRadius: 6, padding: '8px 10px',
              }}>
                <Calendar size={11} color="var(--purple)" />
                <span className="mono" style={{ fontSize: 12 }}>job-{job.id}</span>
                <span style={{ fontSize: 11, color: 'var(--t2)' }}>{job.task_type ?? '—'}</span>
                <div style={{ marginLeft: 'auto', textAlign: 'right' }}>
                  <div className="mono" style={{ fontSize: 11, color: 'var(--purple)' }}>
                    {new Date(job.scheduled_for).toLocaleTimeString()}
                  </div>
                  <div style={{ fontSize: 10, color: 'var(--t2)' }}>
                    {mins === 0 ? 'due now' : `in ${mins}m`}
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function ProviderHealth({ providers }) {
  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <span style={{ fontWeight: 600, fontSize: 13 }}>Provider Health</span>
      {providers.length === 0 ? (
        <div style={{ color: 'var(--t2)', fontSize: 12, textAlign: 'center', padding: '16px 0' }}>
          No providers.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {providers.map(p => {
            const online    = p.status !== 'offline'
            const cpuColor  = p.cpu_usage > 80 ? 'var(--red)' : p.cpu_usage > 50 ? 'var(--amber)' : 'var(--mint)'
            return (
              <div key={p.id} style={{
                display: 'flex', alignItems: 'center', gap: 10,
                background: 'var(--surface)', borderRadius: 6, padding: '8px 10px',
              }}>
                <span style={{
                  width: 7, height: 7, borderRadius: '50%', flexShrink: 0,
                  background: online ? 'var(--mint)' : 'var(--red)',
                }} />
                <span style={{ fontSize: 12, fontWeight: 500, width: 120, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {p.name}
                </span>
                <div style={{ flex: 1 }}>
                  <div style={{ height: 3, background: 'var(--border2)', borderRadius: 2, overflow: 'hidden' }}>
                    <div style={{
                      height: '100%', borderRadius: 2,
                      background: cpuColor,
                      width: `${p.cpu_usage ?? 0}%`,
                      transition: 'width 0.5s ease',
                    }} />
                  </div>
                </div>
                <span className="mono" style={{ fontSize: 10, color: 'var(--t2)', width: 32, textAlign: 'right' }}>
                  {(p.cpu_usage ?? 0).toFixed(0)}%
                </span>
                {p.consecutive_failures > 0 && (
                  <AlertTriangle size={11} color="var(--red)" />
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default function Automation() {
  const { jobs }      = useJobs()
  const { providers } = useProviders()

  const counts = {
    queued:      jobs.filter(j => j.status === 'queued').length,
    running:     jobs.filter(j => j.status === 'running').length,
    completed:   jobs.filter(j => j.status === 'completed').length,
    failed:      jobs.filter(j => j.status === 'failed').length,
    scheduled:   jobs.filter(j => j.status === 'scheduled').length,
    negotiating: jobs.filter(j => j.status === 'negotiating').length,
  }

  return (
    <div className="page" style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>

      {/* Metrics */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(6, 1fr)', gap: 10 }}>
        <MetricPill icon={Clock}       label="Queued"      value={counts.queued}      color="var(--t2)"    />
        <MetricPill icon={Loader2}     label="Running"     value={counts.running}     color="var(--blue)"  />
        <MetricPill icon={CheckCircle} label="Completed"   value={counts.completed}   color="var(--mint)"  />
        <MetricPill icon={XCircle}     label="Failed"      value={counts.failed}      color="var(--red)"   />
        <MetricPill icon={Calendar}    label="Scheduled"   value={counts.scheduled}   color="var(--purple)"/>
        <MetricPill icon={DollarSign}  label="Negotiating" value={counts.negotiating} color="var(--amber)" />
      </div>

      {/* Main */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 320px', gap: 16, flex: 1, minHeight: 0 }}>

        {/* Feed */}
        <div className="card" style={{ display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12, flexShrink: 0 }}>
            <span style={{ fontWeight: 600, fontSize: 13 }}>Agent Activity</span>
            <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
              <span className="pulse" style={{ width: 6, height: 6, borderRadius: '50%', background: 'var(--mint)', display: 'block' }} />
              <span style={{ fontSize: 10, color: 'var(--t2)', fontFamily: 'var(--mono)', textTransform: 'uppercase', letterSpacing: '0.1em' }}>live</span>
            </div>
          </div>
          <div style={{ flex: 1, overflow: 'hidden' }}>
            <AgentFeed jobs={jobs} />
          </div>
        </div>

        {/* Right column */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12, overflowY: 'auto' }}>
          <ScheduleQueue jobs={jobs} />
          <ProviderHealth providers={providers} />
        </div>

      </div>
    </div>
  )
}
