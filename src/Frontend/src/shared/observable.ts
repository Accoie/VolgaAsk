import { useSyncExternalStore } from 'react'

// Подписка нужна только полю ввода или текущему ответу, а не всему рабочему пространству.
export function createObservable<T>(initial: T) {
  let value = initial
  const listeners = new Set<() => void>()
  function subscribe(notify: () => void) {
    listeners.add(notify)
    return () => {
      listeners.delete(notify)
    }
  }
  function set(next: T) {
    if (Object.is(next, value)) return
    value = next
    for (const notify of listeners) notify()
  }
  return { get: () => value, set, subscribe }
}

export function useObservable<T>(source: ReturnType<typeof createObservable<T>>) {
  return useSyncExternalStore(source.subscribe, source.get)
}
