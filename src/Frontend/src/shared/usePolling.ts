import { skipToken, useQuery } from '@tanstack/react-query'
import { freshnessMs, useInvalidateResources, type ResourceGroup } from './queryClient'
import { canRetry, errorMessage } from './http/errors'

export const maxPollingFailures = 3
type PollingOptions<T> = {
  path: string | null
  group?: ResourceGroup
  preview?: boolean
  load: (path: string, signal: AbortSignal) => Promise<T>
  delayMs?: number
  idleIntervalMs?: number
} & ({ pending: (value: T) => boolean; intervalMs: number } | { pending?: never; intervalMs?: never })

export function usePolling<T>(options: PollingOptions<T>) {
  const { path, group, load, pending, intervalMs, idleIntervalMs, delayMs } = options
  const invalidate = useInvalidateResources()
  const query = useQuery<T>({
    queryKey: options.preview ? [group, 'preview', path] : [group, path],
    queryFn: path ? async ({ signal }) => {
      if (delayMs) await waitForInput(delayMs, signal)
      return load(path, signal)
    } : skipToken,
    ...(!group && { gcTime: 0 }),
    staleTime: ({ state }) => {
      if (!group || (state.data && pending?.(state.data))) return 0
      return freshnessMs
    },
    refetchInterval: ({ state }) => {
      if (state.status !== 'success') return false
      if (state.data && pending?.(state.data)) return intervalMs
      return idleIntervalMs ?? false
    },
    retry: (count, error) => !!pending && count + 1 < maxPollingFailures && canRetry(error),
    retryDelay: (count) => (intervalMs ?? 0) * 2 ** count,
  })

  function reload() {
    if (group) invalidate(group)
    else if (path) void query.refetch()
  }

  return {
    value: query.data,
    error: query.error ? errorMessage(query.error) : undefined,
    loading: !!path && query.isPending,
    reload,
  }
}

export function waitForInput(delayMs: number, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    const timer = window.setTimeout(resolve, delayMs)
    signal.addEventListener('abort', () => {
      window.clearTimeout(timer)
      reject(signal.reason)
    }, { once: true })
  })
}
