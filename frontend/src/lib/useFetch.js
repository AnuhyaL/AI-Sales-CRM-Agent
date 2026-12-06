import { useCallback, useEffect, useState } from 'react'
import api, { errorMessage } from '../api/client'

/** GET a URL (re-fetches when url changes). Returns { data, loading, error, reload, setData }. */
export default function useFetch(url, { initial = null } = {}) {
  const [data, setData] = useState(initial)
  const [loading, setLoading] = useState(!!url)
  const [error, setError] = useState(null)

  const reload = useCallback(async (silent = false) => {
    if (!url) return
    if (!silent) setLoading(true)
    setError(null)
    try {
      const res = await api.get(url)
      setData(res.data)
    } catch (err) {
      setError(errorMessage(err, 'Failed to load data'))
    } finally {
      setLoading(false)
    }
  }, [url])

  useEffect(() => { reload() }, [reload])

  return { data, loading, error, reload, setData }
}
