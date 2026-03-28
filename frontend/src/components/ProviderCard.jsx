import GaugeDonut from './GaugeDonut'
import { MapPin, Zap } from 'lucide-react'

const statusBadge = {
  available: 'badge badge-green',
  busy:      'badge badge-yellow',
  offline:   'badge badge-red',
}

function tasks(raw) {
  if (!raw) return []
  return Array.isArray(raw) ? raw : raw.split(',').map(t => t.trim()).filter(Boolean)
}

export default function ProviderCard({ provider, onClick }) {
  const { name, gpu_spec, price, reliability_score, status,
          cpu_usage, memory_usage, storage_usage, supported_tasks,
          latitude, longitude } = provider

  return (
    <div
      className="card card-hover card-accent"
      onClick={() => onClick?.(provider)}
      style={{ display: 'flex', flexDirection: 'column', gap: 12 }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <div>
          <div style={{ fontWeight: 600, fontSize: 13, color: 'var(--t1)', marginBottom: 2 }}>{name}</div>
          <div className="mono" style={{ fontSize: 11, color: 'var(--t2)' }}>{gpu_spec}</div>
        </div>
        <span className={statusBadge[status] ?? 'badge badge-blue'}>{status}</span>
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-around' }}>
        <GaugeDonut value={cpu_usage}     label="CPU" />
        <GaugeDonut value={memory_usage}  label="MEM" />
        <GaugeDonut value={storage_usage} label="DSK" />
      </div>

      <div className="divider" style={{ margin: '4px 0' }} />

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
          <Zap size={12} color="var(--mint)" />
          <span className="mono" style={{ fontSize: 13, fontWeight: 600, color: 'var(--mint)' }}>
            ${price?.toFixed(4)}
          </span>
          <span style={{ fontSize: 11, color: 'var(--t2)' }}>/hr</span>
        </div>
        <span style={{ fontSize: 11, color: 'var(--t2)' }}>
          <span style={{ color: 'var(--mint)', fontWeight: 600 }}>
            {((reliability_score ?? 0) * 100).toFixed(0)}%
          </span> reliable
        </span>
      </div>

      {tasks(supported_tasks).length > 0 && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
          {tasks(supported_tasks).slice(0, 3).map(t => (
            <span key={t} className="badge badge-blue" style={{ fontSize: 10 }}>{t}</span>
          ))}
        </div>
      )}

      {latitude && longitude && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 4, color: 'var(--t2)', fontSize: 11 }}>
          <MapPin size={10} />
          {latitude.toFixed(2)}, {longitude.toFixed(2)}
        </div>
      )}
    </div>
  )
}
