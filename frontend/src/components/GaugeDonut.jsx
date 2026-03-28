function color(v) {
  if (v < 50) return 'var(--mint)'
  if (v < 80) return 'var(--amber)'
  return 'var(--red)'
}

export default function GaugeDonut({ value = 0, label }) {
  const v = Math.min(100, Math.max(0, value))
  const r = 26
  const circ = 2 * Math.PI * r
  const dash = (v / 100) * circ
  const c = color(v)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 5 }}>
      <div style={{ position: 'relative', width: 68, height: 68 }}>
        <svg width="68" height="68" viewBox="0 0 68 68">
          <circle cx="34" cy="34" r={r} fill="none" stroke="var(--border2)" strokeWidth="5" />
          <circle
            cx="34" cy="34" r={r}
            fill="none"
            stroke={c}
            strokeWidth="5"
            strokeDasharray={`${dash} ${circ - dash}`}
            strokeLinecap="round"
            transform="rotate(-90 34 34)"
            style={{ transition: 'stroke-dasharray 0.6s ease' }}
          />
        </svg>
        <span style={{
          position: 'absolute', inset: 0,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontSize: 11, fontFamily: 'var(--mono)', fontWeight: 600, color: c,
        }}>
          {Math.round(v)}%
        </span>
      </div>
      <span style={{ fontSize: 9, color: 'var(--t2)', fontFamily: 'var(--mono)', textTransform: 'uppercase', letterSpacing: '0.1em' }}>
        {label}
      </span>
    </div>
  )
}
