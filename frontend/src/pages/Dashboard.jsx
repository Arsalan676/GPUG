import { useState } from 'react'
import useProviders from '../hooks/useProviders'
import useJobs from '../hooks/useJobs'
import GaugeDonut from '../components/GaugeDonut'

function StatCard({ label, value, color = 'var(--mint)', sub, accent }) {
  return (
    <div className="card" style={{
      display: 'flex', flexDirection: 'column', gap: 8,
      borderLeft: accent ? `3px solid ${accent}` : undefined,
    }}>
      <div className="label">{label}</div>
      <div className="stat-value" style={{ color }}>{value}</div>
      {sub && <div style={{ fontSize: '0.82rem', color: 'var(--t3)' }}>{sub}</div>}
    </div>
  )
}

function ProviderRow({ provider }) {
  const [open, setOpen] = useState(false)
  const {
    name, gpu_spec, status,
    cpu_usage = 0, memory_usage = 0, storage_usage = 0,
    price = 0, reliability_score = 0,
  } = provider

  const vastai      = (name || '').startsWith('VastAI-')
  const displayName = vastai ? `Node #${name.replace('VastAI-', '')}` : name
  const statusColor = status === 'online' ? 'var(--mint)' : status === 'busy' ? 'var(--amber)' : 'var(--red)'

  return (
    <>
      <tr style={{ cursor: 'pointer' }} onClick={() => setOpen(o => !o)}>
        <td>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <span style={{ width: 9, height: 9, borderRadius: '50%', background: statusColor, display: 'inline-block', flexShrink: 0 }} />
            <span style={{ color: 'var(--t1)', fontWeight: 500, fontSize: '0.95rem' }}>{displayName}</span>
            {vastai && (
              <span style={{
                fontSize: '0.65rem', fontWeight: 700, padding: '1px 6px',
                borderRadius: 3, background: 'var(--purple)22',
                color: 'var(--purple)', border: '1px solid var(--purple)33',
              }}>MARKET</span>
            )}
          </div>
        </td>
        <td style={{ color: 'var(--t1)', fontSize: '0.92rem' }}>{gpu_spec}</td>
        <td><span style={{ color: statusColor, fontWeight: 600, textTransform: 'capitalize', fontSize: '0.92rem' }}>{status}</span></td>
        <td style={{ color: 'var(--mint)', fontWeight: 600, fontSize: '0.95rem' }}>${price}/hr</td>
        <td style={{ color: 'var(--t2)', fontSize: '0.92rem' }}>{(reliability_score * 100).toFixed(0)}%</td>
        <td style={{ color: 'var(--t3)', fontSize: '0.92rem' }}>{open ? '▲' : '▼'}</td>
      </tr>
      {open && (
        <tr>
          <td colSpan={6} style={{ padding: '18px 24px', background: 'var(--surface)' }}>
            <div style={{ display: 'flex', gap: 36, alignItems: 'center' }}>
              <GaugeDonut value={Math.round(cpu_usage)}     label="CPU" />
              <GaugeDonut value={Math.round(memory_usage)}  label="MEM" />
              <GaugeDonut value={Math.round(storage_usage)} label="DISK" />
              <div style={{ color: 'var(--t3)', fontSize: '0.88rem', lineHeight: 2 }}>
                <div>CPU:  <span style={{ color: 'var(--t1)' }}>{cpu_usage.toFixed(1)}%</span></div>
                <div>MEM:  <span style={{ color: 'var(--t1)' }}>{memory_usage.toFixed(1)}%</span></div>
                <div>DISK: <span style={{ color: 'var(--t1)' }}>{storage_usage.toFixed(1)}%</span></div>
                {vastai && <div style={{ color: 'var(--purple)', marginTop: 4, fontSize: '0.8rem' }}>Live Vast.ai market data</div>}
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  )
}

export default function Dashboard() {
  const { providers } = useProviders()
  const { jobs }      = useJobs()
  const [tab, setTab] = useState('all')

  const vastaiProviders = providers.filter(p =>  p.name?.startsWith('VastAI-'))
  const localProviders  = providers.filter(p => !p.name?.startsWith('VastAI-'))

  const online    = providers.filter(p => p.status === 'online').length
  const completed = jobs.filter(j => j.status === 'completed').length
  const pending   = jobs.filter(j => j.status === 'pending').length
  const running   = jobs.filter(j => j.status === 'running').length
  const failed    = jobs.filter(j => j.status === 'failed').length

  const avgPrice = providers.length
    ? (providers.reduce((s, p) => s + (p.price || 0), 0) / providers.length).toFixed(2)
    : '—'
  const vastaiAvg = vastaiProviders.length
    ? (vastaiProviders.reduce((s, p) => s + (p.price || 0), 0) / vastaiProviders.length).toFixed(2)
    : '—'

  const displayProviders = tab === 'local'
    ? localProviders
    : tab === 'vastai'
    ? vastaiProviders
    : providers

  return (
    <div className="page">
      <div style={{ marginBottom: 28 }}>
        <h1>Dashboard</h1>
        <p style={{ marginTop: 6 }}>Live overview of the ResourceX compute network</p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 16, marginBottom: 32 }}>
        <StatCard label="Total Providers"    value={providers.length}    color="var(--t1)" />
        <StatCard label="Online"             value={online}              color="var(--mint)" />
        <StatCard label="Local Nodes"        value={localProviders.length}  color="var(--blue)" />
        <StatCard label="Vast.ai Market"     value={vastaiProviders.length} color="var(--purple)" accent="var(--purple)"
          sub={vastaiProviders.length > 0 ? `avg $${vastaiAvg}/hr` : 'sync to populate'} />
        <StatCard label="Jobs Running"       value={running}             color="var(--blue)" />
        <StatCard label="Jobs Completed"     value={completed}           color="var(--mint)" />
        <StatCard label="Jobs Failed"        value={failed}              color="var(--red)" />
        <StatCard label="Avg Market Price"   value={`$${avgPrice}`}      color="var(--amber)" sub="per hour" />
      </div>

      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <div style={{ padding: '20px 24px', borderBottom: '1px solid var(--border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h3>Provider Fleet</h3>
          <div style={{ display: 'flex', gap: 6 }}>
            {[
              { key: 'all',    label: `All (${providers.length})` },
              { key: 'local',  label: `Local (${localProviders.length})` },
              { key: 'vastai', label: `Vast.ai (${vastaiProviders.length})` },
            ].map(({ key, label }) => (
              <button
                key={key}
                className={`btn btn-sm ${tab === key ? 'btn-primary' : 'btn-ghost'}`}
                style={tab === key && key === 'vastai' ? { background: 'var(--purple)', borderColor: 'var(--purple)' } : {}}
                onClick={() => setTab(key)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <div style={{ overflowX: 'auto' }}>
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>GPU</th>
                <th>Status</th>
                <th>Price</th>
                <th>Reliability</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {displayProviders.length === 0 && (
                <tr>
                  <td colSpan={6} style={{ textAlign: 'center', padding: 32, color: 'var(--t3)' }}>
                    {tab === 'vastai' ? 'No Vast.ai providers — click Sync Market on Marketplace' : 'No providers'}
                  </td>
                </tr>
              )}
              {displayProviders.map(p => <ProviderRow key={p.id} provider={p} />)}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
