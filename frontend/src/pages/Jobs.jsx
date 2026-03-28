import { useState } from 'react'
import { useJobs } from '../hooks/useJobs'
import { useProviders } from '../hooks/useProviders'
import { createJob } from '../api'
import BidPanel from '../components/BidPanel'
import { Upload, Loader2, X, ChevronRight, Terminal, Gavel, Info } from 'lucide-react'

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

function SubmitForm() {
  const [script, setScript]     = useState('')
  const [budget, setBudget]     = useState('')
  const [loading, setLoading]   = useState(false)
  const [error, setError]       = useState(null)
  const [success, setSuccess]   = useState(false)

  const submit = async () => {
    if (!script.trim()) return
    setLoading(true); setError(null); setSuccess(false)
    try {
      await createJob({ script, budget: budget ? parseFloat(budget) : null })
      setSuccess(true); setScript(''); setBudget('')
      setTimeout(() => setSuccess(false), 3000)
    } catch (e) {
      setError(e.response?.data?.detail ?? e.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <div style={{ fontWeight: 600, fontSize: 13 }}>Submit Job</div>

      <div>
        <label className="label">Script</label>
        <textarea
          className="textarea"
          rows={7}
          value={script}
          onChange={e => setScript(e.target.value)}
          placeholder={"import time\nprint('Starting...')\ntime.sleep(1)\nprint('Done.')"}
        />
      </div>

      <div>
        <label className="label">Budget (optional)</label>
        <input
          type="number"
          className="input"
          value={budget}
          onChange={e => setBudget(e.target.value)}
          placeholder="0.10"
          step="0.01" min="0"
        />
      </div>

      {error   && <div className="alert alert-error">{error}</div>}
      {success && <div className="alert alert-success">Job submitted — agents are processing.</div>}

      <button
        className="btn btn-primary"
        onClick={submit}
        disabled={loading || !script.trim()}
        style={{ alignSelf: 'flex-start' }}
      >
        {loading ? <Loader2 size={13} className="spin" /> : <Upload size={13} />}
        {loading ? 'Submitting…' : 'Submit Job'}
      </button>
    </div>
  )
}

function JobDetail({ job, providers, onClose }) {
  const [tab, setTab] = useState('output')
  const provider = providers.find(p => p.id === job.current_provider_id)

  return (
    <div className="overlay">
      <div className="modal" style={{ maxWidth: 640 }}>
        <div className="modal-header">
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 3 }}>
              <span className="mono" style={{ fontWeight: 600 }}>job-{job.id}</span>
              <span className={BADGE[job.status] ?? 'badge badge-yellow'}>{job.status}</span>
              {job.task_type && <span className="badge badge-blue">{job.task_type}</span>}
            </div>
            <div style={{ fontSize: 12, color: 'var(--t2)' }}>
              {provider ? provider.name : job.current_provider_id ? `Provider #${job.current_provider_id}` : 'Unassigned'}
              {job.retry_count > 0 && ` · ${job.retry_count} retries`}
            </div>
          </div>
          <button className="btn btn-ghost" style={{ padding: '4px 8px' }} onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        <div className="tabs">
          {[
            { id: 'output', label: 'Output',    icon: Terminal },
            { id: 'bids',   label: 'Bid Panel', icon: Gavel    },
            { id: 'meta',   label: 'Details',   icon: Info     },
          ].map(({ id, label, icon: Icon }) => (
            <button key={id} className={`tab ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>
              <Icon size={12} />{label}
            </button>
          ))}
        </div>

        <div className="modal-body">
          {tab === 'output' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {job.result ? (
                <pre className="code-block">{job.result}</pre>
              ) : (
                <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 6, padding: 24, textAlign: 'center', color: 'var(--t2)', fontSize: 13 }}>
                  {job.status === 'running' ? 'Job is running…' : 'No output yet.'}
                </div>
              )}
              {job.error && (
                <pre className="code-block" style={{ color: 'var(--red)', borderColor: 'rgba(239,68,68,0.2)', background: 'rgba(239,68,68,0.04)' }}>
                  {job.error}
                </pre>
              )}
            </div>
          )}

          {tab === 'bids' && <BidPanel jobId={job.id} />}

          {tab === 'meta' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {job.diagnosis && (
                <div className="alert alert-error">{job.diagnosis}</div>
              )}
              <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden' }}>
                {[
                  ['Job ID',    job.id],
                  ['Status',    job.status],
                  ['Task Type', job.task_type ?? '—'],
                  ['Provider',  provider?.name ?? (job.current_provider_id ? `#${job.current_provider_id}` : '—')],
                  ['Retries',   job.retry_count],
                  ['Budget',    job.budget ? `$${job.budget}` : '—'],
                  ['Created',   new Date(job.created_at).toLocaleString()],
                  ['Scheduled', job.scheduled_for ? new Date(job.scheduled_for).toLocaleString() : '—'],
                ].map(([k, v]) => (
                  <div key={k} style={{
                    display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                    padding: '8px 14px', borderBottom: '1px solid var(--border)',
                  }}>
                    <span style={{ fontSize: 12, color: 'var(--t2)' }}>{k}</span>
                    <span className="mono" style={{ fontSize: 12 }}>{v}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export default function Jobs() {
  const { jobs, loading } = useJobs()
  const { providers }     = useProviders()
  const [selected, setSelected] = useState(null)

  const sorted = [...jobs].sort((a, b) => new Date(b.created_at) - new Date(a.created_at))

  return (
    <div style={{ display: 'flex', height: 'calc(100vh - 52px)', overflow: 'hidden', gap: 16, padding: 16 }}>

      {/* Left: submit */}
      <div style={{ width: 340, flexShrink: 0, overflowY: 'auto' }}>
        <SubmitForm />
      </div>

      {/* Right: table */}
      <div className="card" style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden', padding: 0 }}>
        <div style={{ padding: '14px 16px', borderBottom: '1px solid var(--border)', flexShrink: 0 }}>
          <span style={{ fontWeight: 600, fontSize: 13 }}>Jobs</span>
          <span style={{ fontSize: 12, color: 'var(--t2)', marginLeft: 6 }}>({jobs.length})</span>
        </div>

        <div style={{ flex: 1, overflowY: 'auto' }}>
          {loading && (
            <div style={{ padding: 24, display: 'flex', flexDirection: 'column', gap: 8 }}>
              {[...Array(4)].map((_, i) => (
                <div key={i} style={{ height: 40, background: 'var(--surface)', borderRadius: 6, opacity: 0.6 }} />
              ))}
            </div>
          )}

          {!loading && sorted.length === 0 && (
            <div style={{ padding: 48, textAlign: 'center', color: 'var(--t2)', fontSize: 13 }}>
              No jobs yet. Submit one on the left.
            </div>
          )}

          {!loading && sorted.length > 0 && (
            <table className="table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Provider</th>
                  <th>Retries</th>
                  <th>Time</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {sorted.map(job => {
                  const prov = providers.find(p => p.id === job.current_provider_id)
                  return (
                    <tr key={job.id} onClick={() => setSelected(job)}>
                      <td className="mono" style={{ color: 'var(--t2)', fontSize: 12 }}>#{job.id}</td>
                      <td style={{ color: 'var(--t2)', fontSize: 12 }}>{job.task_type ?? '—'}</td>
                      <td><span className={BADGE[job.status] ?? 'badge badge-yellow'}>{job.status}</span></td>
                      <td style={{ fontSize: 12 }}>{prov?.name ?? (job.current_provider_id ? `#${job.current_provider_id}` : '—')}</td>
                      <td className="mono" style={{ fontSize: 12, color: 'var(--t2)' }}>{job.retry_count}</td>
                      <td className="mono" style={{ fontSize: 11, color: 'var(--t2)' }}>{new Date(job.created_at).toLocaleTimeString()}</td>
                      <td><ChevronRight size={13} color="var(--t2)" /></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {selected && (
        <JobDetail job={selected} providers={providers} onClose={() => setSelected(null)} />
      )}
    </div>
  )
}
