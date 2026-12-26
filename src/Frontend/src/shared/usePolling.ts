import { useEffect, useState } from 'react'
import { canRetry, errorMessage } from './http/errors'

export const maxPollingFailures = 3
type PollingOptions<T> = {
  path: string | null
  load: (path: string, signal: AbortSignal) => Promise<T>
  delayMs?: number
  idleIntervalMs?: number
} & ({ pending: (value: T) => boolean; intervalMs: number } | { pending?: never; intervalMs?: never })
type PollingResult<T> = { path: string; value?: T; error?: string }

export function usePolling<T>(options: PollingOptions<T>) {
  const { path, load, pending, intervalMs, idleIntervalMs, delayMs = 0 } = options
  const [result, setResult] = useState<PollingResult<T>>()
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    setResult(undefined)
    if (!path) return
    const controller = new AbortController()
    const resource = { path, load, delayMs, idleIntervalMs }
    const policy = pending ? { pending, intervalMs } : undefined
    const stop = startPolling(resource, controller.signal, setResult, policy)
    return () => {
      controller.abort()
      stop()
    }
  }, [path, load, pending, intervalMs, idleIntervalMs, delayMs, revision])
  const current = result?.path === path ? result : undefined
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
      update({ path, value })
      if (!policy?.pending(value)) {
        if (resource.idleIntervalMs) timer = window.setTimeout(refreshVisible, resource.idleIntervalMs)
        return
      }
      failures = 0
    } catch (error) {
      if (signal.aborted) return
      failures++
      if (!policy || !canRetry(error) || failures >= maxPollingFailures) {
        update({ path, error: errorMessage(error) })
        return
      }
    }
    timer = window.setTimeout(refresh, policy.intervalMs * 2 ** Math.max(0, failures - 1))
  }
  return () => window.clearTimeout(timer)
}
