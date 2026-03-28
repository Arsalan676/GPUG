import { useState, useEffect } from 'react'
import { getJobs } from '../api'

export function useJobs(interval = 3000) {
  const [jobs, setJobs]       = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError]     = useState(null)

  useEffect(() => {
    let cancelled = false
    const fetch = async () => {
      try {
        const { data } = await getJobs()
        if (!cancelled) { setJobs(data); setError(null) }
      } catch (err) {
        if (!cancelled) setError(err.message)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    fetch()
    const id = setInterval(fetch, interval)
    return () => { cancelled = true; clearInterval(id) }
  }, [interval])

  return { jobs, loading, error }
}
