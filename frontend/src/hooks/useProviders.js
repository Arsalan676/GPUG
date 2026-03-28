import { useState, useEffect } from 'react'
import { getProviders } from '../api'

export function useProviders(interval = 5000) {
  const [providers, setProviders] = useState([])
  const [loading, setLoading]     = useState(true)
  const [error, setError]         = useState(null)

  useEffect(() => {
    let cancelled = false
    const fetch = async () => {
      try {
        const { data } = await getProviders()
        if (!cancelled) { setProviders(data); setError(null) }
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

  return { providers, loading, error }
}
