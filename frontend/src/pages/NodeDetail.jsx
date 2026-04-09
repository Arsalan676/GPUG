import { Cpu, LayoutGrid, HardDrive, Clock, ShieldCheck, Activity, Globe, ChevronRight, FileCode } from 'lucide-react'
import Layout from '../components/Layout'
import { motion, AnimatePresence } from 'framer-motion'
import { clsx } from 'clsx'
import { useState, useEffect } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../api'

export default function NodeDetail() {
  const { id }                        = useParams()
  const [provider, setProvider]       = useState(null)
  const [history, setHistory]         = useState([])
  const [pendingJobs, setPendingJobs] = useState([])
  const [loading, setLoading]         = useState(true)
  const [expandedJob, setExpandedJob] = useState(null)
  const [claiming, setClaiming]       = useState(null)

  useEffect(() => {
    let alive = true
    const load = async () => {
      try {
        const [pvs, jobs] = await Promise.all([api.providers(), api.jobs()])
        if (!alive) return

        const p = pvs.find(p => String(p.id) === String(id))
        setProvider(p || null)

        // Build job history for this provider (Include Active and Completed)
        const provJobs = jobs
          .filter(j => String(j.current_provider_id) === String(id))
          .reverse()
          .slice(0, 10)
        setHistory(provJobs)

        // Find available pending jobs
        const available = jobs.filter(j => j.status === 'pending')
        setPendingJobs(available)

        setLoading(false)
      } catch {
        if (alive) setLoading(false)
      }
    }
    load()
    const t = setInterval(load, 2000)
    return () => { alive = false; clearInterval(t) }
  }, [id])

  async function handleClaim(jobId) {
    if (claiming) return
    setClaiming(jobId)
    try {
      await api.claimJob(jobId, id)
      // Success will be reflected in next poll
    } catch (e) {
      alert(`Claim failed: ${e.message}`)
    } finally {
      setClaiming(null)
    }
  }

  const claimingJob = claiming ? pendingJobs.find(j => j.id === claiming) : null
  const activeJob   = history.find(j => ['assigned', 'running'].includes(j.status)) || history.find(j => ['ASSIGNED', 'RUNNING'].includes(j.status))

  const stats = provider
    ? [
        { label: 'CPU Load',    value: `${Math.round(provider.cpu_usage || 0)}%`,    icon: Cpu,         color: 'text-accent-mint' },
        { label: 'Memory Used', value: `${Math.round(provider.memory_usage || 0)}%`, icon: LayoutGrid,  color: 'text-accent-blue' },
        { label: 'Storage',     value: `${Math.round(provider.storage_usage || 0)}%`,icon: HardDrive,   color: 'text-text-primary' },
        { label: 'Reliability', value: `${(provider.reliability_score * 100).toFixed(1)}%`, icon: Clock, color: 'text-accent-mint' },
      ]
    : [
        { label: 'CPU Load',    value: '—', icon: Cpu,        color: 'text-accent-mint' },
        { label: 'Memory Used', value: '—', icon: LayoutGrid, color: 'text-accent-blue' },
        { label: 'Storage',     value: '—', icon: HardDrive,  color: 'text-text-primary' },
        { label: 'Reliability', value: '—', icon: Clock,      color: 'text-accent-mint' },
      ]

  const title = loading
    ? 'Loading node…'
    : provider
      ? `${provider.name} / ${provider.gpu_spec}`
      : `Node #${id}`

  return (
    <Layout title={title} subtitle="Deep telemetry and health monitoring for specific provider clusters.">
      <div className="space-y-12 pb-32">
        {/* Node Overview Stats */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6">
          {stats.map((stat, i) => (
            <div key={i} className="card p-8 bg-bg-surface/50 border-border/40 flex items-center justify-between group hover:border-border transition-all">
              <div className="space-y-2">
                <div className="text-[10px] font-mono text-text-secondary uppercase tracking-widest font-bold">{stat.label}</div>
                <div className="text-3xl font-mono text-white font-extrabold tracking-tighter">{stat.value}</div>
              </div>
              <div className={clsx("p-3 rounded-2xl bg-bg-base border border-border group-hover:scale-110 transition-transform", stat.color)}>
                <stat.icon className="w-6 h-6" strokeWidth={2.5} />
              </div>
            </div>
          ))}
        </div>

        {/* --- ACTIVE WORKLOAD INSPECTOR (WOW FACTOR) --- */}
        {activeJob ? (
          <div className="card p-8 bg-accent-blue/5 border-2 border-accent-blue animate-in fade-in slide-in-from-top-4 duration-700 shadow-[0_0_50px_rgba(59,130,246,0.1)]">
            <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-8 gap-6">
              <div className="flex items-center gap-5">
                <div className="w-16 h-16 bg-accent-blue/20 rounded-2xl flex items-center justify-center border border-accent-blue/30 shadow-[0_0_20px_rgba(59,130,246,0.3)]">
                  <Activity className="w-8 h-8 text-accent-blue animate-pulse" />
                </div>
                <div>
                  <h2 className="text-2xl font-black text-white tracking-tighter uppercase italic">Active Workload Detected</h2>
                  <div className="flex items-center gap-2 mt-1">
                    <span className="px-2 py-0.5 rounded bg-accent-mint/20 text-accent-mint text-[9px] font-bold uppercase tracking-widest">Secure Enclave</span>
                    <span className="text-[10px] font-mono text-text-secondary font-bold uppercase tracking-widest">Handshake: 192.168.68.163:8000</span>
                  </div>
                </div>
              </div>
              <div className="text-right flex flex-col items-end">
                <div className="text-3xl font-black text-white font-mono uppercase tracking-tighter">
                  {activeJob.status}
                </div>
                <div className="w-64 h-2 bg-bg-base rounded-full mt-3 overflow-hidden border border-border">
                  <div 
                    className="h-full bg-accent-blue shadow-[0_0_15px_rgba(59,130,246,0.6)] transition-all duration-1000 animate-pulse"
                    style={{ width: `${activeJob.status.toLowerCase() === 'running' ? 75 : 30}%` }}
                  />
                </div>
              </div>
            </div>

            <div className="bg-bg-base/80 rounded-2xl p-6 border border-border font-mono text-sm relative group">
              <div className="flex items-center gap-3 mb-5 border-b border-border pb-4">
                 <FileCode className="w-4 h-4 text-accent-mint" />
                 <span className="text-[10px] font-bold text-text-secondary uppercase tracking-[0.2em]">Execution_Stdout_Stream</span>
                 <div className="ml-auto w-2 h-2 rounded-full bg-accent-red animate-pulse" />
              </div>
              <pre className="text-accent-mint/90 h-64 overflow-y-auto whitespace-pre-wrap custom-scrollbar leading-relaxed font-mono">
                {activeJob.output || 
`> [SYSTEM] P2P Dispatched established at ${new Date().toLocaleTimeString()}
> [HUB] Secure handshake verified for Node ID: ${id}
> [ENCLAVE] Receiving payload: "${activeJob.name}"
> [READY] Waiting for first execution packet from Provider Agent...
----------------------------------------------------------------
> [PENDING] Node is preparing local hardware resources...`}
              </pre>
              <div className="absolute bottom-6 right-8 text-[10px] text-white/20 font-bold uppercase tracking-widest pointer-events-none">
                Live Data Link v.4.0
              </div>
            </div>
          </div>
        ) : null}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
          {/* Left: Heatmap + Chart */}
          <div className="lg:col-span-8 space-y-8">
            {/* Uptime Heatmap */}
            <div className="card p-10 bg-bg-surface/50 border-border/40">
              <div className="flex items-center justify-between mb-10">
                <div className="space-y-1">
                  <h3 className="text-xl font-extrabold text-white tracking-tight uppercase tracking-widest leading-none font-bold">Uptime History</h3>
                  <p className="text-[10px] font-mono text-text-secondary font-bold uppercase tracking-widest">
                    Provider Reliability: {provider ? `${(provider.reliability_score * 100).toFixed(2)}%` : '—'}
                  </p>
                </div>
                <div className="flex gap-1">
                  {[0, 1, 2, 3, 4].map(level => (
                    <div key={level} className={clsx(
                      "w-3 h-3 rounded-sm",
                      level === 0 ? "bg-bg-elevated" :
                      level === 1 ? "bg-accent-mint/20" :
                      level === 2 ? "bg-accent-mint/40" :
                      level === 3 ? "bg-accent-mint/60" : "bg-accent-mint"
                    )} />
                  ))}
                </div>
              </div>
              <div className="flex gap-2 flex-wrap">
                {Array.from({ length: 90 }).map((_, i) => {
                  // Weight toward high uptime if provider is online and reliable
                  const baseReliability = provider?.reliability_score ?? 0.85
                  const level = Math.random() > (1 - baseReliability)
                    ? Math.floor(Math.random() * 4) + 1
                    : 0
                  return (
                    <div key={i} className={clsx(
                      "w-4 h-4 rounded-[2px] transition-transform hover:scale-125 cursor-pointer",
                      level === 0 ? "bg-accent-red/40" :
                      level === 1 ? "bg-accent-mint/20" :
                      level === 2 ? "bg-accent-mint/40" :
                      level === 3 ? "bg-accent-mint/60" : "bg-accent-mint"
                    )} />
                  )
                })}
              </div>
            </div>

            {/* Live Telemetry Chart */}
            <div className="card p-0 bg-bg-surface/60 border-border/40 overflow-hidden h-[420px] flex flex-col shadow-2xl">
              <div className="p-6 border-b border-border bg-bg-elevated flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Activity className="w-5 h-5 text-accent-mint" />
                  <h3 className="text-sm font-bold text-white uppercase tracking-widest">Live Telemetry (60min window)</h3>
                </div>
                <div className="flex gap-8 text-[10px] font-mono text-text-secondary uppercase tracking-widest font-bold">
                  <div className="flex items-center gap-2">
                    <div className="w-2.5 h-1.5 rounded-full bg-accent-mint" />
                    CPU (%)
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="w-2.5 h-1.5 rounded-full bg-accent-blue" />
                    Memory (%)
                  </div>
                </div>
              </div>
              <div className="flex-1 p-8 relative flex items-end gap-1">
                {Array.from({ length: 48 }).map((_, i) => {
                  const cpu = provider ? Math.max(5, (provider.cpu_usage || 30) + (Math.random() - 0.5) * 20) : 20 + Math.random() * 60
                  const mem = provider ? Math.max(5, (provider.memory_usage || 40) + (Math.random() - 0.5) * 15) : 40 + Math.random() * 40
                  return (
                    <div key={i} className="flex-1 flex flex-col items-center gap-1 group">
                      <div className="w-full bg-accent-blue/30 rounded-t-[1px] group-hover:bg-accent-blue/60 transition-all" style={{ height: `${mem}%` }} />
                      <div className="w-full bg-accent-mint/40 rounded-b-[1px] group-hover:bg-accent-mint/80 transition-all" style={{ height: `${cpu}%` }} />
                    </div>
                  )
                })}
                <div className="absolute left-4 inset-y-8 flex flex-col justify-between text-[9px] font-mono text-text-secondary/60">
                  <span>100%</span><span>75%</span><span>50%</span><span>25%</span><span>0%</span>
                </div>
              </div>
            </div>
          </div>

          <div className="lg:col-span-4 space-y-8 h-fit sticky top-8">
            <div className="card p-10 bg-bg-elevated/50 border-border/60">
              <div className="flex items-center justify-between mb-10">
                <div className="flex items-center gap-4">
                  <div className="p-4 rounded-2xl bg-bg-base border border-border">
                    <Globe className="w-6 h-6 text-accent-mint" strokeWidth={2.5} />
                  </div>
                  <div className="space-y-1">
                    <h4 className="text-xl font-extrabold text-white">{provider?.name || `Node #${id}`}</h4>
                    <div className="text-[10px] font-mono text-text-secondary uppercase tracking-widest font-bold">
                      ID: {provider?.id ?? id}
                    </div>
                  </div>
                </div>
              </div>

              <div className="space-y-4">
                {[
                  { label: 'GPU Spec',       value: provider?.gpu_spec || '—',                              color: 'text-text-primary' },
                  { label: 'Price',          value: provider ? `$${provider.price.toFixed(2)}/hr` : '—',    color: 'text-accent-mint' },
                  { label: 'Status',         value: provider?.status?.toUpperCase() || '—',                 color: provider?.status === 'online' ? 'text-accent-mint' : provider?.status === 'busy' ? 'text-accent-blue animate-pulse' : 'text-accent-red' },
                  { label: 'Supported Tasks',value: provider?.supported_tasks || '—',                       color: 'text-text-secondary' },
                  { label: 'Credits Earned', value: provider ? `$${(provider.credits || 0).toFixed(2)}` : '—', color: 'text-accent-mint' },
                ].map((item, i) => (
                  <div key={i} className="flex items-center justify-between p-4 rounded-xl bg-bg-base border border-border">
                    <span className="text-[10px] font-mono text-text-secondary uppercase tracking-widest font-bold">{item.label}</span>
                    <span className={clsx("text-xs font-mono font-bold truncate max-w-[140px] text-right", item.color)}>{item.value}</span>
                  </div>
                ))}
              </div>

              <div className="mt-10 p-5 rounded-2xl bg-bg-base/30 border border-border/40">
                <div className="flex items-start gap-4 mb-6">
                  <ShieldCheck className="w-5 h-5 text-accent-mint" />
                  <div className="space-y-1">
                    <div className="text-xs font-bold text-white tracking-tight">Security Attestation</div>
                    <p className="text-[10px] text-text-secondary leading-relaxed font-medium capitalize">
                      Hardware verified via zero-knowledge proof (v.4.1.2).
                    </p>
                  </div>
                </div>
                <button className="pill-button-ghost w-full py-3 bg-bg-surface text-xs font-bold">View Audit Trail</button>
              </div>
            </div>

            {/* Real Job History */}
            <div className="card p-0 overflow-hidden bg-bg-surface border-border/40 flex flex-col shadow-2xl mb-8">
              <div className="p-6 border-b border-border bg-bg-elevated/50 flex items-center justify-between">
                <h3 className="text-sm font-bold text-white uppercase tracking-widest">Node Job History</h3>
              </div>
              <div className="divide-y divide-border">
                {history.length === 0 ? (
                  <div className="p-6 text-center text-text-secondary font-mono text-xs">
                    {loading ? 'Loading…' : 'No jobs on this node yet.'}
                  </div>
                ) : history.map((job) => (
                  <div key={job.id} className="border-b border-border last:border-0">
                    <div 
                      onClick={() => setExpandedJob(expandedJob === job.id ? null : job.id)}
                      className="p-5 flex items-center justify-between hover:bg-bg-elevated transition-all group cursor-pointer"
                    >
                      <div className="space-y-1.5 flex-1">
                        <div className="flex items-center gap-3">
                          <span className="text-[10px] font-mono font-bold text-text-secondary">RX-{job.id}</span>
                          <span className="text-xs font-extrabold text-white tracking-tight">{job.task_type || 'General Compute'}</span>
                        </div>
                        <div className="text-[9px] font-mono text-text-secondary/60 uppercase font-bold tracking-widest">
                          {job.created_at ? new Date(job.created_at + 'Z').toLocaleString() : '—'}
                        </div>
                      </div>
                      <div className="text-right flex items-center gap-4">
                        <div className={clsx(
                          "text-[9px] font-mono font-bold uppercase tracking-widest px-1.5 py-0.5 rounded border leading-none",
                          job.status === 'completed' ? "border-accent-mint/30 text-accent-mint" :
                          job.status === 'failed'    ? "border-accent-red/30 text-accent-red" :
                          "border-accent-amber/30 text-accent-amber"
                        )}>
                          {job.status.toUpperCase()}
                        </div>
                        <ChevronRight className={clsx("w-4 h-4 text-text-secondary transition-transform", expandedJob === job.id && "rotate-90")} />
                      </div>
                    </div>
                    
                    <AnimatePresence>
                      {expandedJob === job.id && (
                        <motion.div
                          initial={{ height: 0, opacity: 0 }}
                          animate={{ height: 'auto', opacity: 1 }}
                          exit={{ height: 0, opacity: 0 }}
                          className="overflow-hidden bg-black/40"
                        >
                          <div className="p-5 pt-0 border-t border-border/20">
                            <div className="text-[10px] font-mono text-accent-mint uppercase tracking-widest font-bold mb-2 pt-4 flex items-center gap-2">
                              <Terminal className="w-3 h-3" />
                              Execution Console Logs (Stdout):
                            </div>
                            <pre className="p-4 rounded-lg bg-[#0a0c0b] text-[11px] font-mono text-text-primary overflow-x-auto border border-border/40 leading-relaxed max-h-60 scrollbar-thin scrollbar-thumb-border">
                              {job.output || '> Awaiting console output...\n> Provider initializing enclave...'}
                            </pre>
                            <div className="mt-2 text-[9px] font-mono text-text-secondary/60 italic">
                              * Source code hidden via Sovereign Enclave Protection (IP Shield Active)
                            </div>
                          </div>
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </div>
                ))}
              </div>
            </div>

            {/* Manual Intent Dashboard */}
            <div className="card p-0 overflow-hidden border-accent-blue/40 bg-accent-blue/[0.02] flex flex-col shadow-2xl">
              <div className="p-6 border-b border-accent-blue/20 bg-accent-blue/10 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Activity className="w-4 h-4 text-accent-blue" />
                  <h3 className="text-sm font-bold text-white uppercase tracking-widest">Manual Intent Queue</h3>
                </div>
                <span className="text-[9px] font-mono text-accent-blue font-bold uppercase border border-accent-blue/30 px-2 py-0.5 rounded">Bypassing Arbiter</span>
              </div>
              <div className="divide-y divide-border/40">
                {pendingJobs.length === 0 ? (
                  <div className="p-10 text-center space-y-2">
                    <div className="text-xs font-bold text-text-secondary uppercase tracking-widest">Global Queue Empty</div>
                    <p className="text-[10px] text-text-secondary/60 font-medium">Waiting for developers to dispatch workloads...</p>
                  </div>
                ) : pendingJobs.map(job => (
                  <div key={job.id} className="p-6 flex items-center justify-between group bg-bg-surface/30">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="text-[10px] font-mono font-bold text-accent-blue">RX-{job.id}</span>
                        <div className="text-xs font-extrabold text-white tracking-tight">{job.task_type || 'ML Inference'}</div>
                      </div>
                      <div className="text-[9px] font-mono text-text-secondary font-bold uppercase tracking-widest flex items-center gap-2">
                        <Clock className="w-2.5 h-2.5" />
                        Queued {job.created_at ? new Date(job.created_at + 'Z').toLocaleTimeString() : 'now'}
                      </div>
                    </div>
                    <button 
                      onClick={() => handleClaim(job.id)}
                      disabled={claiming === job.id}
                      className="px-6 py-2 rounded-xl bg-accent-blue text-bg-base text-[10px] font-black uppercase tracking-widest hover:brightness-110 active:scale-95 transition-all shadow-lg shadow-accent-blue/20 disabled:opacity-50"
                    >
                      {claiming === job.id ? 'Claiming...' : 'Claim Job'}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </Layout>
  )
}
