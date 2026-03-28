import { MapContainer, TileLayer, CircleMarker, Popup } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'

const STATUS_COLOR = {
  available: '#1fc96b',
  busy:      '#f59e0b',
  offline:   '#ef4444',
}

export default function MapView({ providers, onSelect }) {
  return (
    <MapContainer
      center={[20, 0]}
      zoom={2}
      minZoom={2}
      scrollWheelZoom
      style={{ height: '100%', width: '100%', borderRadius: 10 }}
    >
      <TileLayer
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        attribution="&copy; OpenStreetMap contributors"
      />
      {providers.filter(p => p.latitude && p.longitude).map(p => (
        <CircleMarker
          key={p.id}
          center={[p.latitude, p.longitude]}
          radius={8}
          pathOptions={{
            color:       STATUS_COLOR[p.status] ?? '#4f8ef7',
            fillColor:   STATUS_COLOR[p.status] ?? '#4f8ef7',
            fillOpacity: 0.9,
            weight:      2,
          }}
          eventHandlers={{ click: () => onSelect?.(p) }}
        >
          <Popup>
            <div style={{ fontFamily: 'Inter, sans-serif', fontSize: 12, minWidth: 160 }}>
              <div style={{ fontWeight: 700, marginBottom: 4 }}>{p.name}</div>
              <div style={{ color: '#6b6b8a', marginBottom: 6 }}>{p.gpu_spec}</div>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                <span style={{ color: '#1fc96b', fontWeight: 600 }}>${p.price?.toFixed(4)}/hr</span>
                <span>{((p.reliability_score ?? 0) * 100).toFixed(0)}% reliable</span>
              </div>
              <button
                onClick={() => onSelect?.(p)}
                style={{
                  width: '100%', padding: '6px', background: '#1fc96b',
                  color: '#09090f', border: 'none', borderRadius: 6,
                  fontWeight: 600, fontSize: 12, cursor: 'pointer',
                }}
              >
                Select Provider
              </button>
            </div>
          </Popup>
        </CircleMarker>
      ))}
    </MapContainer>
  )
}
