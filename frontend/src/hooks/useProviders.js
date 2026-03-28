import { useState, useEffect } from 'react'
import { getProviders } from '../api'

export default function useProviders() {
  const [providers, setProviders] = useState([])
  const [loading, setLoading]     = useState(true)
  const [error, setError]         = useState(null)

  useEffect(() => {
    let active = true

    async function fetch() {
      try {
        const res = await getProviders()
        const data = res.data
        if (active) setProviders(Array.isArray(data) ? data : [])
      } catch (e) {
        if (active) setError(e)
      } finally {
        if (active) setLoading(false)
      }
    }

    fetch()
    const id = setInterval(fetch, 5000)
    return () => { active = false; clearInterval(id) }
  }, [])

  return { providers, loading, error }
}
