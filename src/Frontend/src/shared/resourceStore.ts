import { createStore } from 'zustand/vanilla'

export type ResourceGroup = 'accounts' | 'profile' | 'knowledge' | 'templates' | 'applications' | 'suggestions' | 'history'
export type ResourceSnapshot<T> = { value?: T; error?: string; updatedAt: number; pending?: boolean }
type Subscription = { readers: number; stop: () => void }
type ResourceState = {
  entries: ReadonlyMap<string, ResourceSnapshot<unknown>>
  revisions: Partial<Record<ResourceGroup | 'local', number>>
}

const maxSavedResources = 48
const maxSavedPreviews = 3
export const freshnessMs = 30_000

export function createResourceStore() {
  const store = createStore<ResourceState>(() => ({ entries: new Map(), revisions: {} }))
  const subscriptions = new Map<string, Subscription>()

  function save(key: string, data: ResourceSnapshot<unknown>) {
    const entries = new Map(store.getState().entries)
    entries.delete(key)
    entries.set(key, data)
    trimInactiveEntries(entries, subscriptions)
    store.setState({ entries })
  }

  function watch(key: string, start: () => () => void) {
    const subscription = subscriptions.get(key) ?? { readers: 0, stop: start() }
    subscriptions.set(key, subscription)
    subscription.readers++
    return () => {
      subscription.readers--
      if (subscription.readers) return
      subscription.stop()
      subscriptions.delete(key)
      if (store.getState().entries.get(key)?.error) remove(key)
    }
  }

  function remove(key: string) {
    const entries = new Map(store.getState().entries)
    if (entries.delete(key)) store.setState({ entries })
  }

  function invalidate(...groups: (ResourceGroup | 'local')[]) {
    const { entries, revisions } = store.getState()
    const remaining = new Map(entries)
    const next = { ...revisions }
    for (const group of groups) {
      next[group] = (next[group] ?? 0) + 1
      for (const key of remaining.keys()) {
        if (key.startsWith(group + ':')) remaining.delete(key)
      }
    }
    store.setState({ entries: remaining, revisions: next })
  }

  function age(key: string) {
    const entry = store.getState().entries.get(key)
    if (!entry || entry.pending || entry.error) return Infinity
    return Date.now() - entry.updatedAt
  }

  return { store, watch, save, invalidate, remove, age }
}

function trimInactiveEntries(entries: Map<string, ResourceSnapshot<unknown>>, active: Map<string, Subscription>) {
  let previews = 0
  for (const [key, entry] of Array.from(entries).reverse()) {
    if (!(entry.value instanceof Blob)) continue
    previews++
    if (previews > maxSavedPreviews && !active.has(key)) entries.delete(key)
  }
  for (const key of entries.keys()) {
    if (entries.size <= maxSavedResources) break
    if (!active.has(key)) entries.delete(key)
  }
}
