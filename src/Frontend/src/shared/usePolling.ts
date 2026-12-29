import { useEffect, useMemo, useState } from 'react'
import { canRetry, errorMessage } from './http/errors'

export const maxPollingFailures = 3
type PollingOptions<T> = {
  path: string | null
  load: (path: string, signal: AbortSignal) => Promise<T>
  delayMs?: number
  idleIntervalMs?: number
} & ({ pending: (value: T) => boolean; intervalMs: number } | { pending?: never; intervalMs?: never })
type PollingResult<T> = { value?: T; error?: string }

export function usePolling<T>(options: PollingOptions<T>) {
  const { path, load, pending, intervalMs, idleIntervalMs, delayMs = 0 } = options
  const request = useMemo(() => ({ path, load, delayMs, idleIntervalMs }), [path, load, delayMs, idleIntervalMs])
  const [result, setResult] = useState<{ request: typeof request; data: PollingResult<T> }>()
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    const resource = { ...request, path }
    const policy = pending ? { pending, intervalMs } : undefined
    const stop = startPolling(resource, controller.signal, (data) => setResult({ request, data }), policy)
    return () => {
      controller.abort()
      stop()
    }
  }, [path, request, pending, intervalMs, revision])
  const current = result?.request === request ? result.data : undefined
  function reload() {
    setResult(undefined)
    setRevision((value) => value + 1)
  }
  return { value: current?.value, error: current?.error, loading: !!path && !current, reload }
}

type PollingPolicy<T> = { pending: (value: T) => boolean; intervalMs: number }

function startPolling<T>(
  resource: { path: string; load: PollingOptions<T>['load']; delayMs: number; idleIntervalMs?: number },
  signal: AbortSignal,
  update: (value: PollingResult<T>) => void,
  policy?: PollingPolicy<T>
) {
  const { path, load, delayMs } = resource
  let failures = 0
  let timer = window.setTimeout(refresh, delayMs)
  function refreshVisible() {
    if (document.hidden) {
      timer = window.setTimeout(refreshVisible, resource.idleIntervalMs)
      return
    }
    void refresh()
  }
  async function refresh() {
    try {
      const value = await load(path, signal)
      if (signal.aborted) return
      update({ value })
      if (!policy?.pending(value)) {
        if (resource.idleIntervalMs) timer = window.setTimeout(refreshVisible, resource.idleIntervalMs)
        return
      }
      failures = 0
    } catch (error) {
      if (signal.aborted) return
      failures++
      if (!policy || !canRetry(error) || failures >= maxPollingFailures) {
        update({ error: errorMessage(error) })
        return
      }
    }
    timer = window.setTimeout(refresh, policy.intervalMs * 2 ** Math.max(0, failures - 1))
  }
  return () => window.clearTimeout(timer)
}
