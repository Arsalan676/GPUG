import { useState } from 'react'
import { useProviders } from '../hooks/useProviders'
import { useJobs } from '../hooks/useJobs'
import { createJob } from '../api'
import MapView from '../components/MapView'
import ProviderCard from '../components/ProviderCard'
import { X, Upload, Loader2 } from 'lucide-react'

function JobModal({ provider, onClose }) {
  const [script, setScript]   = useState('')
  const [budget, setBudget]   = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError]     = useState(null)
  const [done, setDone]       = useState(false)

  const submit = async () => {
    if (!script.trim()) return
    setLoading(true); setError(null)
    try {
      await createJob({ script, budget: budget ? parseFloat(budget) : null })
      setDone(true)
      setTimeout(onClose, 1200)
    } catch (e) {
      setError(e.response?.data?.detail ?? e.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="overlay" style={{ zIndex: 1000 }}>
      <div className="modal">
        <div className="modal-header">
          <div>
            <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 2 }}>Submit Job</div>
            <div style={{ fontSize: 12, color: 'var(--t2)' }}>
              Target: <span style={{ color: 'var(--mint)' }}>{provider.name}</span>
              {' · '}${provider.price?.toFixed(4)}/hr
            </div>
          </div>
          <button className="btn btn-ghost" style={{ padding: '4px 8px' }} onClick={onClose}>
            <X size={15} />
          </button>
        </div>

        <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div>
            <label className="label">Script</label>
            <textarea
              className="textarea"
              rows={9}
              value={script}
              onChange={e => setScript(e.target.value)}
              placeholder={"print('hello from ResourceX')"}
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
              step="0.01"
              min="0"
            />
          </div>
          {error && <div className="alert alert-error">{error}</div>}
          {done  && <div className="alert alert-success">Job submitted — agents are processing.</div>}
        </div>

        <div className="modal-footer">
          <button className="btn btn-ghost" onClick={onClose}>Cancel</button>
          <button
            className="btn btn-primary"
            onClick={submit}
            disabled={loading || !script.trim() || done}
          >
            {loading ? <Loader2 size={13} className="spin" /> : <Upload size={13} />}
            {loading ? 'Submitting…' : 'Submit Job'}
          </button>
        </div>
      </div>
    </div>
  )
}

export default function Marketplace() {
  const { providers, loading } = useProviders()
  const { jobs }               = useJobs()
  const [modal, setModal]      = useState(null)

  const available  = providers.filter(p => p.status === 'available').length
  const running    = jobs.filter(j => j.status === 'running').length

  return (
    <div style={{ display: 'flex', height: 'calc(100vh - 52px)', overflow: 'hidden' }}>
      {/* Sidebar */}
      <div style={{
        width: 300, flexShrink: 0,
        display: 'flex', flexDirection: 'column',
        borderRight: '1px solid var(--border)',
        background: 'var(--surface)',
        overflow: 'hidden',
      }}>
        <div style={{ padding: '16px', borderBottom: '1px solid var(--border)', flexShrink: 0 }}>
          <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 2 }}>Providers</div>
          <div style={{ fontSize: 12, color: 'var(--t2)' }}>
            {available} available · {running} jobs running
          </div>
        </div>

        <div style={{ flex: 1, overflowY: 'auto', padding: 12, display: 'flex', flexDirection: 'column', gap: 10 }}>
          {loading && [...Array(3)].map((_, i) => (
            <div key={i} style={{ height: 180, background: 'var(--card)', borderRadius: 10, opacity: 0.5 }} />
          ))}
          {!loading && providers.map(p => (
            <ProviderCard key={p.id} provider={p} onClick={setModal} />
          ))}
          {!loading && providers.length === 0 && (
            <div style={{ color: 'var(--t2)', fontSize: 13, textAlign: 'center', paddingTop: 40 }}>
              No providers registered yet.
            </div>
          )}
        </div>
      </div>

      {/* Map */}
      <div style={{ flex: 1, padding: 16 }}>
        <MapView providers={providers} onSelect={setModal} />
      </div>

      {modal && <JobModal provider={modal} onClose={() => setModal(null)} />}
    </div>
  )
}
