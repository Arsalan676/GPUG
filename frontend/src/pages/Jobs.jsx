import { useState } from 'react'
import useJobs from '../hooks/useJobs'
import { getJobBids, createJob } from '../api'
import BidPanel from '../components/BidPanel'

function fmtTime(ts) {
  if (!ts) return '—'
  const d = new Date(ts)
  return isNaN(d) ? '—' : d.toLocaleTimeString()
}

const STATUS_CLASS = { completed: 'badge-mint', failed: 'badge-red', running: 'badge-blue', pending: 'badge-amber' }

function SubmitForm({ onDone }) {
  const [form, setForm]       = useState({ task_type: 'llm_inference', gpu_count: 1, max_price_per_hour: 1, priority: 'normal', payload: '' })
  const [status, setStatus]   = useState(null)
  const [loading, setLoading] = useState(false)

  function set(k, v) { setForm(f => ({ ...f, [k]: v })) }

  async function submit(e) {
    e.preventDefault()
    setLoading(true)
    try {
      const r = await createJob({ ...form, gpu_count: Number(form.gpu_count), max_price_per_hour: Number(form.max_price_per_hour) })
      setStatus({ ok: true, msg: `Job ${r.data.id} submitted!` })
      onDone && onDone()
    } catch {
      setStatus({ ok: false, msg: 'Submission failed.' })
    } finally {
      setLoading(false)
    }
  }

  return (
    <form onSubmit={submit} style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <h3>New Job</h3>
      <div>
        <label>Task Type</label>
        <select className="input" value={form.task_type} onChange={e => set('task_type', e.target.value)}>
          {['llm_inference','image_generation','training','fine_tuning','embedding'].map(t => <option key={t} value={t}>{t}</option>)}
        </select>
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 }}>
        <div>
          <label>GPU Count</label>
          <input className="input" type="number" min={1} max={16} value={form.gpu_count} onChange={e => set('gpu_count', e.target.value)} />
        </div>
        <div>
          <label>Max $/hr</label>
          <input className="input" type="number" min={0.1} step={0.1} value={form.max_price_per_hour} onChange={e => set('max_price_per_hour', e.target.value)} />
        </div>
      </div>
      <div>
        <label>Priority</label>
        <select className="input" value={form.priority} onChange={e => set('priority', e.target.value)}>
          <option value="low">Low</option>
          <option value="normal">Normal</option>
          <option value="high">High</option>
        </select>
      </div>
      <div>
        <label>Payload (optional)</label>
        <textarea className="textarea" placeholder='{"prompt": "…"}' value={form.payload} onChange={e => set('payload', e.target.value)} />
      </div>
      {status && <div className={`alert ${status.ok ? 'alert-success' : 'alert-error'}`}>{status.msg}</div>}
      <button type="submit" className="btn btn-primary" disabled={loading} style={{ width: '100%', justifyContent: 'center' }}>
        {loading ? 'Submitting…' : 'Submit Job'}
      </button>
    </form>
  )
}

export default function Jobs() {
  const { jobs, loading } = useJobs()
  const [activeJob, setActiveJob] = useState(null)
  const [tab, setTab]             = useState('all')

  const filtered = tab === 'all' ? jobs : jobs.filter(j => j.status === tab)

  return (
    <div style={{ display: 'grid', gridTemplateColumns: '380px 1fr', height: 'calc(100vh - 64px)' }}>
      <div style={{ borderRight: '1px solid var(--border)', overflowY: 'auto', padding: 24 }}>
        <SubmitForm />
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
        <div style={{ padding: '20px 28px 0' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
            <h2>Jobs</h2>
            <span style={{ color: 'var(--t3)', fontSize: '0.88rem' }}>{jobs.length} total</span>
          </div>
          <div className="tabs">
            {['all','pending','running','completed','failed'].map(s => (
              <div key={s} className={`tab ${tab === s ? 'active' : ''}`} onClick={() => setTab(s)}>
                {s.charAt(0).toUpperCase() + s.slice(1)}
              </div>
            ))}
          </div>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: activeJob ? '1fr 380px' : '1fr', flex: 1, overflow: 'hidden' }}>
          <div style={{ overflowY: 'auto', padding: '0 28px 28px' }}>
            {loading && <div style={{ color: 'var(--t3)', padding: 24 }}>Loading…</div>}
            <table className="table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Task</th>
                  <th>Status</th>
                  <th>Provider</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {filtered.length === 0 && (
                  <tr><td colSpan={5} style={{ textAlign: 'center', padding: 32, color: 'var(--t3)' }}>No jobs yet</td></tr>
                )}
                {filtered.map(j => (
                  <tr key={j.id}
                    style={{ cursor: 'pointer', background: activeJob?.id === j.id ? 'var(--surface)' : undefined }}
                    onClick={() => setActiveJob(j)}>
                    <td><span className="mono" style={{ color: 'var(--t1)', fontSize: '0.85rem' }}>#{j.id}</span></td>
                    <td style={{ color: 'var(--t1)' }}>{j.task_type}</td>
                    <td><span className={`badge ${STATUS_CLASS[j.status] || 'badge-gray'}`}>{j.status}</span></td>
                    <td style={{ color: 'var(--t2)' }}>{j.current_provider_id || '—'}</td>
                    <td style={{ color: 'var(--t3)', fontSize: '0.85rem' }}>{fmtTime(j.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {activeJob && (
            <div style={{ borderLeft: '1px solid var(--border)', overflowY: 'auto', padding: 24 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
                <h3>Job #{activeJob.id}</h3>
                <button className="btn btn-ghost btn-sm" onClick={() => setActiveJob(null)}>✕</button>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10, fontSize: '0.9rem', marginBottom: 24 }}>
                {[
                  ['Task',      activeJob.task_type],
                  ['Status',    activeJob.status],
                  ['Provider',  activeJob.current_provider_id || '—'],
                  ['Retries',   activeJob.retry_count ?? 0],
                  ['Created',   fmtTime(activeJob.created_at)],
                  ['Diagnosis', activeJob.diagnosis],
                ].filter(([, v]) => v != null && v !== '').map(([k, v]) => (
                  <div key={k} style={{ display: 'flex', justifyContent: 'space-between', padding: '8px 0', borderBottom: '1px solid var(--border)44' }}>
                    <span style={{ color: 'var(--t3)' }}>{k}</span>
                    <span style={{ color: 'var(--t1)', fontWeight: 500, maxWidth: '60%', textAlign: 'right' }}>{v}</span>
                  </div>
                ))}
              </div>
              {activeJob.result && (
                <div style={{ marginBottom: 20 }}>
                  <div className="label" style={{ marginBottom: 8 }}>Output</div>
                  <div className="code-block">{activeJob.result}</div>
                </div>
              )}
              {activeJob.error && (
                <div style={{ marginBottom: 20 }}>
                  <div className="label" style={{ marginBottom: 8, color: 'var(--red)' }}>Error</div>
                  <div className="code-block" style={{ color: 'var(--red)' }}>{activeJob.error}</div>
                </div>
              )}
              <BidPanel jobId={activeJob.id} />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
