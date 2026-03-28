import { NavLink } from 'react-router-dom'
import { Cpu } from 'lucide-react'

const links = [
  { to: '/marketplace', label: 'Marketplace' },
  { to: '/dashboard',   label: 'Dashboard'   },
  { to: '/jobs',        label: 'Jobs'        },
  { to: '/automation',  label: 'Automation'  },
]

export default function Nav() {
  return (
    <nav style={{
      position: 'fixed', top: 0, left: 0, right: 0, zIndex: 50,
      height: 52,
      background: 'rgba(9,9,15,0.92)',
      backdropFilter: 'blur(16px)',
      borderBottom: '1px solid var(--border)',
      display: 'flex', alignItems: 'center',
      padding: '0 24px', gap: 8,
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginRight: 16 }}>
        <Cpu size={15} color="var(--mint)" />
        <span style={{ fontWeight: 700, fontSize: 14, letterSpacing: '-0.04em', color: 'white' }}>
          Resource<span style={{ color: 'var(--mint)' }}>X</span>
        </span>
      </div>

      <div style={{ display: 'flex', gap: 2 }}>
        {links.map(({ to, label }) => (
          <NavLink
            key={to}
            to={to}
            className="nav-link"
            style={({ isActive }) => ({
              padding: '5px 12px',
              borderRadius: 6,
              fontSize: 13,
              fontWeight: 500,
              color: isActive ? 'var(--mint)' : 'var(--t2)',
              background: isActive ? 'rgba(31,201,107,0.08)' : 'transparent',
              transition: 'all 0.15s',
            })}
          >
            {label}
          </NavLink>
        ))}
      </div>

      <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 6 }}>
        <span className="pulse" style={{
          width: 6, height: 6, borderRadius: '50%',
          background: 'var(--mint)', display: 'block',
        }} />
        <span style={{ fontSize: 10, color: 'var(--t2)', fontFamily: 'var(--mono)', textTransform: 'uppercase', letterSpacing: '0.1em' }}>
          live
        </span>
      </div>
    </nav>
  )
}
