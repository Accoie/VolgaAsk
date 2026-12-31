import { useEffect, useMemo } from 'react'
import { useStore } from 'zustand'
import { useResources } from './ResourceProvider'
import { createResourceStore, freshnessMs, type ResourceGroup, type ResourceSnapshot } from './resourceStore'
import { canRetry, errorMessage } from './http/errors'

export const maxPollingFailures = 3
type PollingOptions<T> = {
  path: string | null
  group?: ResourceGroup
  load: (path: string, signal: AbortSignal) => Promise<T>
  delayMs?: number
  idleIntervalMs?: number
} & ({ pending: (value: T) => boolean; intervalMs: number } | { pending?: never; intervalMs?: never })
type PollingResult<T> = Omit<ResourceSnapshot<T>, 'updatedAt'>

export function usePolling<T>(options: PollingOptions<T>) {
  const { path, group, load, pending, intervalMs, idleIntervalMs, delayMs = 0 } = options
  const shared = useResources()
  const resources = useMemo(() => group ? shared : createResourceStore(), [group, shared])
  const scope = group ?? 'local'
  const key = scope + ':' + path
  const revision = useStore(resources.store, (state) => state.revisions[scope])
  const current = useStore(resources.store, (state) => state.entries.get(key)) as ResourceSnapshot<T> | undefined

  useEffect(() => {
    if (!path) return
    const unsubscribe = resources.watch(key, () => {
      const age = resources.age(key)
      const fresh = age < freshnessMs
      if (fresh && !idleIntervalMs) return () => {}
      const delay = fresh && idleIntervalMs ? Math.max(0, idleIntervalMs - age) : delayMs
      const resource = { path, load, delayMs: delay, idleIntervalMs }
      const policy = pending ? { pending, intervalMs } : undefined
      return startPolling(resource, (data) => {
        if (resources.store.getState().revisions[scope] !== revision) return
        resources.save(key, { ...data, updatedAt: Date.now() })
      }, policy)
    })
    return () => {
      unsubscribe()
      if (!group) resources.remove(key)
    }
  }, [path, group, key, scope, resources, load, delayMs, idleIntervalMs, pending, intervalMs, revision])

  function reload() {
    resources.invalidate(scope)
  }
  return { value: current?.value, error: current?.error, loading: !!path && !current, reload }
}

type PollingPolicy<T> = { pending: (value: T) => boolean; intervalMs: number }

function startPolling<T>(
  resource: { path: string; load: PollingOptions<T>['load']; delayMs: number; idleIntervalMs?: number },
  update: (value: PollingResult<T>) => void,
  policy?: PollingPolicy<T>
) {
  const { path, load, delayMs } = resource
  const controller = new AbortController()
  const { signal } = controller
  let failures = 0
  let timer = window.setTimeout(refresh, delayMs)
  function scheduleIdleRefresh() {
    if (resource.idleIntervalMs) timer = window.setTimeout(refreshVisible, resource.idleIntervalMs)
  }
  function refreshVisible() {
    if (document.hidden) {
      scheduleIdleRefresh()
      return
    }
    void refresh()
  }
  async function refresh() {
    try {
      const value = await load(path, signal)
      if (signal.aborted) return
      const pending = policy?.pending(value)
      update({ value, pending })
      if (!policy || !pending) {
        scheduleIdleRefresh()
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
  return () => {
    controller.abort()
    window.clearTimeout(timer)
  }
}
