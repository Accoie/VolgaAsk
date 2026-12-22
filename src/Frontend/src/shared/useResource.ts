import { requestJson } from './http/client'
import { usePolling } from './usePolling'

export const searchDelayMs = 250

function loadResource<T>(path: string, signal: AbortSignal) {
  return requestJson<T>(path, { signal })
}

export function useResource<T>(path: string | null, delayMs = 0) {
  const resource = usePolling<T>({ path, load: loadResource<T>, delayMs })
  return { ...resource, error: resource.error ?? '' }
}
