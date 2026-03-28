import { useState } from 'react'
import useProviders from '../hooks/useProviders'
import ProviderCard from '../components/ProviderCard'
import MapView from '../components/MapView'
import { createJob, triggerVastaiSync } from '../api'

const TASK_TYPES = ['llm_inference', 'image_generation', 'training', 'fine_tuning', 'embedding']

function JobModal({ provider, onClose }) {
  const [form, setForm]       = useState({ task_type: 'llm_inference', gpu_count: 1, max_price_per_hour: provider?.price || 1, priority: 'normal', payload: '' })
  const [status, setStatus]   = useState(null)
  const [loading, setLoading] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setLoading(true)
    setStatus(null)
    try {
      await createJob({
        ...form,
        preferred_provider:  provider?.id,
        gpu_count:           Number(form.gpu_count),
        max_price_per_hour:  Number(form.max_price_per_hour),
      })
      setStatus({ ok: true, msg: 'Job submitted — agents are bidding now.' })
      setTimeout(onClose, 2200)
    } catch {
      setStatus({ ok: false, msg: 'Submission failed.' })
    } finally {
      setLoading(false)
    }
  }

  function set(k, v) { setForm(f => ({ ...f, [k]: v })) }

  const isVastai = (provider?.name || '').startsWith('VastAI-')

  return (
    <div className="overlay" onClick={onClose}>
      <div className="modal" onClick={e => e.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 24 }}>
          <h2>Submit Job</h2>
          <button className="btn btn-ghost btn-sm" onClick={onClose}>✕</button>
        </div>

        {provider && (
          <div className={`alert ${isVastai ? 'alert-info' : 'alert-success'}`} style={{ marginBottom: 20 }}>
            {isVastai ? 'Vast.ai Market — ' : 'Local — '}
            <strong>{provider.name}</strong> — {provider.gpu_spec} @ ${provider.price}/hr
          </div>
        )}

        <form onSubmit={submit} style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          <div>
            <label>Task Type</label>
            <select className="input" value={form.task_type} onChange={e => set('task_type', e.target.value)}>
              {TASK_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
            </select>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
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
            <label>Payload (optional JSON)</label>
            <textarea className="textarea" placeholder='{"prompt": "Hello world"}' value={form.payload} onChange={e => set('payload', e.target.value)} />
          </div>

          {status && <div className={`alert ${status.ok ? 'alert-success' : 'alert-error'}`}>{status.msg}</div>}

          <div style={{ display: 'flex', gap: 12, justifyContent: 'flex-end', marginTop: 4 }}>
            <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              {loading ? 'Submitting…' : 'Submit Job'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default function Marketplace() {
  const { providers, loading } = useProviders()
  const [selected, setSelected]     = useState(null)
  const [view, setView]             = useState('grid')
  const [search, setSearch]         = useState('')
  const [sourceFilter, setSource]   = useState('all')
  const [syncing, setSyncing]       = useState(false)
  const [syncMsg, setSyncMsg]       = useState(null)

  const local  = providers.filter(p => !p.name?.startsWith('VastAI-'))
  const vastai = providers.filter(p =>  p.name?.startsWith('VastAI-'))

  const bySource = sourceFilter === 'local'
    ? local
    : sourceFilter === 'vastai'
    ? vastai
    : providers

  const filtered = bySource.filter(p => {
    const q = search.toLowerCase()
    return !q
      || (p.name        || '').toLowerCase().includes(q)
      || (p.gpu_spec    || '').toLowerCase().includes(q)
      || (p.location    || '').toLowerCase().includes(q)
  })

  async function syncMarket() {
    setSyncing(true)
    setSyncMsg(null)
    try {
      const r = await triggerVastaiSync()
      setSyncMsg(`+${r.data.added} new, ${r.data.updated} updated from Vast.ai market`)
    } catch {
      setSyncMsg('Sync failed — check backend logs')
    } finally {
      setSyncing(false)
    }
  }

  return (
    <div style={{ display: 'flex', height: 'calc(100vh - 64px)' }}>
      <div style={{ width: 340, flexShrink: 0, borderRight: '1px solid var(--border)', display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
        <div style={{ padding: '20px 20px 14px', borderBottom: '1px solid var(--border)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
            <h2>
              Providers
              <span style={{ color: 'var(--t3)', fontWeight: 400, fontSize: '1rem', marginLeft: 8 }}>
                ({filtered.length})
              </span>
            </h2>
            <button
              className="btn btn-sm"
              style={{ borderColor: 'var(--purple)', color: 'var(--purple)', fontSize: '0.78rem' }}
              onClick={syncMarket}
              disabled={syncing}
            >
              {syncing ? 'Syncing…' : '⟳ Sync Market'}
            </button>
          </div>

          {syncMsg && (
            <div className="alert alert-info" style={{ marginBottom: 12, fontSize: '0.82rem', padding: '8px 12px' }}>
              {syncMsg}
            </div>
          )}

          <input
            className="input"
            placeholder="Search GPU, location…"
            value={search}
            onChange={e => setSearch(e.target.value)}
            style={{ marginBottom: 12 }}
          />

          <div style={{ display: 'flex', gap: 6, marginBottom: 10 }}>
            {[
              { key: 'all',    label: `All (${providers.length})` },
              { key: 'local',  label: `Local (${local.length})` },
              { key: 'vastai', label: `Vast.ai (${vastai.length})` },
            ].map(({ key, label }) => (
              <button
                key={key}
                className={`btn btn-sm ${sourceFilter === key ? 'btn-primary' : 'btn-ghost'}`}
                style={sourceFilter === key && key === 'vastai' ? { background: 'var(--purple)', borderColor: 'var(--purple)' } : {}}
                onClick={() => setSource(key)}
              >
                {label}
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', gap: 6 }}>
            <button className={`btn btn-sm ${view === 'grid' ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setView('grid')}>Grid</button>
            <button className={`btn btn-sm ${view === 'map'  ? 'btn-primary' : 'btn-ghost'}`} onClick={() => setView('map')}>Map</button>
          </div>
        </div>

        <div style={{ overflowY: 'auto', padding: 16, display: 'flex', flexDirection: 'column', gap: 14, flex: 1 }}>
          {loading && <div style={{ color: 'var(--t3)', padding: 16 }}>Loading…</div>}
          {!loading && filtered.length === 0 && (
            <div style={{ color: 'var(--t3)', padding: 16 }}>
              {sourceFilter === 'vastai' && vastai.length === 0
                ? 'No Vast.ai providers yet — click Sync Market'
                : 'No providers found'}
            </div>
          )}
          {filtered.map(p => <ProviderCard key={p.id} provider={p} onSelect={setSelected} />)}
        </div>
      </div>

      <div style={{ flex: 1, position: 'relative', overflow: 'hidden' }}>
        {view === 'map'
          ? <MapView providers={filtered} onSelect={setSelected} />
          : (
            <div style={{ padding: 28, overflowY: 'auto', height: '100%' }}>
              {vastai.length > 0 && sourceFilter !== 'local' && (
                <div className="alert alert-info" style={{ marginBottom: 22, fontSize: '0.9rem' }}>
                  <strong>{vastai.length} live Vast.ai nodes</strong> are participating in auctions — prices update every 5 minutes from the real market.
                </div>
              )}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: 18 }}>
                {filtered.map(p => <ProviderCard key={p.id} provider={p} onSelect={setSelected} />)}
              </div>
            </div>
          )
        }
      </div>

      {selected && <JobModal provider={selected} onClose={() => setSelected(null)} />}
    </div>
  )
}
