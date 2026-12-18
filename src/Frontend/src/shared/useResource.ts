import { useEffect, useState } from 'react'
import { api, errorMessage } from './api'

export const searchDelayMs = 250

type Resource<T> = { path: string; value?: T; error?: string }

export function useResource<T>(path: string | null, delay = 0) {
  const [resource, setResource] = useState<Resource<T>>()
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    const { signal } = controller
    async function load(url: string) {
      try {
        const value = await api<T>(url, { signal })
        if (!signal.aborted) setResource({ path: url, value })
      } catch (error) {
        if (!signal.aborted) setResource({ path: url, error: errorMessage(error) })
      }
    }
    const timer = window.setTimeout(() => void load(path), delay)
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [path, delay, revision])

  function reload() {
    setResource(undefined)
    setRevision(current => current + 1)
  }

  const current = resource?.path === path ? resource : undefined
  return { value: current?.value, error: current?.error ?? '', loading: !!path && !current, reload }
}
