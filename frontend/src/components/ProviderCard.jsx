import GaugeDonut from './GaugeDonut'

function isVastai(name) {
  return (name || '').startsWith('VastAI-')
}

function displayName(name) {
  if (isVastai(name)) {
    const id = name.replace('VastAI-', '')
    return { title: `Node #${id}`, sub: 'Vast.ai Market' }
  }
  return { title: name, sub: 'Local Node' }
}

export default function ProviderCard({ provider, onSelect }) {
  const {
    name, gpu_spec, price = 0, location = '—',
    cpu_usage = 0, memory_usage = 0, storage_usage = 0,
    status = 'unknown', supported_tasks = [],
    reliability_score = 0,
  } = provider

  const tasks = Array.isArray(supported_tasks)
    ? supported_tasks
    : String(supported_tasks).split(',').map(t => t.trim()).filter(Boolean)

  const statusColor = status === 'online' ? 'var(--mint)' : status === 'busy' ? 'var(--amber)' : 'var(--red)'
  const vastai      = isVastai(name)
  const { title, sub } = displayName(name)

  return (
    <div className="card card-hover" style={{
      display: 'flex', flexDirection: 'column', gap: 18,
      borderLeft: `3px solid ${vastai ? 'var(--purple)' : 'var(--mint)'}`,
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <span style={{ fontWeight: 600, fontSize: '1.05rem', color: 'var(--t1)' }}>{title}</span>
            {vastai && (
              <span style={{
                fontSize: '0.68rem', fontWeight: 700, padding: '2px 7px',
                borderRadius: 4, background: 'var(--purple)22',
                color: 'var(--purple)', border: '1px solid var(--purple)44',
                textTransform: 'uppercase', letterSpacing: '.06em',
              }}>Live Market</span>
            )}
          </div>
          <div style={{ fontSize: '0.85rem', color: 'var(--t2)', marginTop: 3 }}>{gpu_spec}</div>
          <div style={{ fontSize: '0.78rem', color: 'var(--t3)', marginTop: 2 }}>{sub}</div>
        </div>
        <span style={{
          width: 9, height: 9, borderRadius: '50%', background: statusColor,
          display: 'inline-block', marginTop: 5, flexShrink: 0,
          boxShadow: `0 0 6px ${statusColor}`,
        }} />
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-around' }}>
        <GaugeDonut value={Math.round(cpu_usage)}     label="CPU" />
        <GaugeDonut value={Math.round(memory_usage)}  label="MEM" />
        <GaugeDonut value={Math.round(storage_usage)} label="DISK" />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px 16px' }}>
        <div>
          <div className="label">Price</div>
          <div style={{ fontSize: '0.95rem', color: 'var(--mint)', fontWeight: 700, marginTop: 3 }}>${price}/hr</div>
        </div>
        <div>
          <div className="label">Reliability</div>
          <div style={{ fontSize: '0.9rem', color: 'var(--t1)', marginTop: 3 }}>{(reliability_score * 100).toFixed(0)}%</div>
        </div>
        <div>
          <div className="label">Status</div>
          <div style={{ fontSize: '0.9rem', color: statusColor, fontWeight: 600, marginTop: 3, textTransform: 'capitalize' }}>{status}</div>
        </div>
        {location && location !== '—' && (
          <div>
            <div className="label">Location</div>
            <div style={{ fontSize: '0.9rem', color: 'var(--t1)', marginTop: 3 }}>{location}</div>
          </div>
        )}
      </div>

      {tasks.length > 0 && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
          {tasks.map(t => (
            <span key={t} className={`badge ${vastai ? 'badge-purple' : 'badge-blue'}`}>{t}</span>
          ))}
        </div>
      )}

      {onSelect && (
        <button
          className="btn btn-primary"
          style={{ width: '100%', justifyContent: 'center', marginTop: 4 }}
          onClick={() => onSelect(provider)}
        >
          Select Provider
        </button>
      )}
    </div>
  )
}
