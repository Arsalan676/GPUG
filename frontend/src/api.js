/**
 * api.js — Thin fetch wrapper for the ResourceX FastAPI backend.
 * Points to the Host IP (192.168.68.163) for cross-laptop demo.
 */

const BASE = 'http://192.168.68.163:8000'
const AGENT_BASE = 'http://192.168.68.163:9001'

async function req(path, opts = {}) {
  const res = await fetch(BASE + path, opts)
  if (!res.ok) {
    let errorMessage = `Error ${res.status}`
    try {
      const data = await res.json()
      if (data.detail) errorMessage = data.detail
    } catch (e) {
      // If not JSON, use the status text
      errorMessage = res.statusText || errorMessage
    }
    throw new Error(errorMessage)
  }
  return res.json()
}

export const api = {
  // Providers
  providers: (params) => {
    const q = params ? '?' + new URLSearchParams(params) : ''
    return req(`/providers${q}`)
  },
  fairness: () => req('/providers/fairness'),

  // Jobs
  jobs:      ()     => req('/jobs'),
  job:       (id)   => req(`/jobs/${id}`),
  jobBids:   (id)   => req(`/jobs/${id}/bids`),
  createJob: (data) => req('/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }),
  claimJob: (jobId, providerId) => req(`/jobs/${jobId}/claim/${providerId}`, { method: 'POST' }),

  // ML
  retrainML: () => req('/ml/retrain', { method: 'POST' }),

  // Provider Agent (port 9001 via /agent proxy)
  agentHealth: () => fetch(`${AGENT_BASE}/health`).then(r => r.json()),
}

// ─── Helpers shared across pages ─────────────────────────────────────────────

/** Map backend job status → frontend badge label */
export const STATUS_MAP = {
  pending:   'BIDDING',
  assigned:  'ASSIGNED',
  running:   'RUNNING',
  completed: 'COMPLETED',
  failed:    'FAILED',
  migrating: 'MIGRATING',
  scheduled: 'BIDDING',
}

/** Default progress % per status (we have no real progress stream) */
export const PROGRESS_MAP = {
  pending: 0, assigned: 30, running: 65, completed: 100,
  failed: 0, migrating: 45, scheduled: 0,
}

/** Try to extract VRAM string ("80GB") from a gpu_spec string */
export function parseVRAM(spec = '') {
  const m = spec.match(/(\d+\s*GB)/i)
  return m ? m[1].replace(/\s/, '').toUpperCase() : 'N/A'
}

/** Crude region label from lat/lon */
export function getRegion(lat, lon) {
  if (!lat && !lon) return 'Local'
  if (lat > 5  && lat < 40 && lon > 65  && lon < 100) return 'South Asia'
  if (lat > 35 && lat < 72 && lon > -25 && lon < 45)  return 'Europe'
  if (lat > 15 && lat < 65 && lon > -140 && lon < -55) return 'N. America'
  if (lat > -50 && lat < 40 && lon > 100 && lon < 180) return 'Asia-Pacific'
  return 'Global'
}

/** Shape a raw backend provider into what the Marketplace card expects */
export function mapProvider(p) {
  return {
    id:           p.id,
    name:         p.gpu_spec || p.name,
    providerName: p.name,
    status:       p.status === 'online' ? 'ONLINE' : 'OFFLINE',
    vram:         parseVRAM(p.gpu_spec),
    cuda:         'N/A',
    tdp:          'N/A',
    price:        `$${Number(p.price).toFixed(2)}`,
    priceRaw:     Number(p.price),
    reliability:  +(p.reliability_score * 100).toFixed(1),
    location:     getRegion(p.latitude, p.longitude),
    latency:      'N/A',
    cpu_usage:    p.cpu_usage   || 0,
    memory_usage: p.memory_usage || 0,
    credits:      p.credits     || 0,
    supported_tasks: p.supported_tasks || '',
    lat:          p.latitude  || 0,
    lon:          p.longitude || 0,
  }
}

/** Shape a raw backend job into what Jobs page cards expect */
export function mapJob(j, providers = []) {
  const provider = providers.find(p => p.id === j.current_provider_id)
  return {
    id:            `RX-${j.id}`,
    _id:           j.id,
    name:          j.task_type || 'General Compute',
    status:        STATUS_MAP[j.status] || 'BIDDING',
    progress:      PROGRESS_MAP[j.status] ?? 0,
    gpu:           provider ? provider.gpu_spec : '—',
    node:          provider ? provider.name    : '—',
    time:          j.created_at
                     ? new Date(j.created_at + 'Z').toLocaleTimeString()
                     : '—',
    cost:          provider ? `$${Number(provider.price).toFixed(2)}/hr` : '—',
    error:         j.error || undefined,
    diagnosis:     j.diagnosis || undefined,
    result:        j.result   || undefined,
    xai_breakdown: j.xai_breakdown || null,
    script:        j.script || null,
    time_raw:      j.created_at || null,
    output:        j.output || null,
  }
}
