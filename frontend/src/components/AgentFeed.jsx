import { Clock, CheckCircle, XCircle, Loader2, Calendar, DollarSign, Zap } from 'lucide-react'

const STATUS = {
  queued:      { icon: Clock,        color: 'var(--t2)'    },
  running:     { icon: Loader2,      color: 'var(--blue)'  },
  completed:   { icon: CheckCircle,  color: 'var(--mint)'  },
  failed:      { icon: XCircle,      color: 'var(--red)'   },
  retrying:    { icon: Zap,          color: 'var(--amber)' },
  scheduled:   { icon: Calendar,     color: 'var(--purple)'},
  negotiating: { icon: DollarSign,   color: 'var(--amber)' },
  bidding:     { icon: Zap,          color: 'var(--blue)'  },
}

const BADGE = {
  completed:   'badge badge-green',
  failed:      'badge badge-red',
  running:     'badge badge-blue',
  scheduled:   'badge badge-purple',
  queued:      'badge badge-yellow',
  retrying:    'badge badge-yellow',
  negotiating: 'badge badge-yellow',
  bidding:     'badge badge-blue',
}

function FeedItem({ job }) {
  const s = STATUS[job.status] ?? STATUS.queued
  const Icon = s.icon

  return (
    <div style={{
      display: 'flex', alignItems: 'flex-start', gap: 10,
      padding: '10px 0',
      borderBottom: '1px solid var(--border)',
    }}>
      <Icon size={13} color={s.color} style={{ marginTop: 2, flexShrink: 0 }} />

      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 2 }}>
          <span className="mono" style={{ fontSize: 12, color: 'var(--t1)', fontWeight: 500 }}>
            job-{job.id}
          </span>
          <span className={BADGE[job.status] ?? 'badge badge-yellow'}>{job.status}</span>
          {job.task_type && (
            <span style={{ fontSize: 11, color: 'var(--t2)' }}>{job.task_type}</span>
          )}
        </div>

        {job.current_provider_id && (
          <div style={{ fontSize: 11, color: 'var(--t2)' }}>Provider #{job.current_provider_id}</div>
        )}
        {job.scheduled_for && (
          <div className="mono" style={{ fontSize: 11, color: 'var(--purple)' }}>
            scheduled → {new Date(job.scheduled_for).toLocaleTimeString()}
          </div>
        )}
        {job.diagnosis && (
          <div style={{ fontSize: 11, color: 'var(--red)', marginTop: 2, lineHeight: 1.4 }}>
            {job.diagnosis.split('|')[0]?.trim()}
          </div>
        )}
        {job.retry_count > 0 && (
          <div style={{ fontSize: 11, color: 'var(--amber)' }}>retry #{job.retry_count}</div>
        )}
      </div>

      <span className="mono" style={{ fontSize: 10, color: 'var(--t2)', flexShrink: 0 }}>
        {new Date(job.created_at).toLocaleTimeString()}
      </span>
    </div>
  )
}

export default function AgentFeed({ jobs }) {
  const sorted = [...jobs].sort((a, b) => new Date(b.created_at) - new Date(a.created_at))

  if (sorted.length === 0) return (
    <div style={{ color: 'var(--t2)', fontSize: 13, textAlign: 'center', padding: 40 }}>
      No activity yet. Submit a job to get started.
    </div>
  )

  return (
    <div style={{ overflowY: 'auto', maxHeight: '100%' }}>
      {sorted.map(job => <FeedItem key={job.id} job={job} />)}
    </div>
  )
}
