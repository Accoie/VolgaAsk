import { useLayoutEffect, useState } from 'react'

export function readSession<T>(key: string, fallback: T): T {
  try {
    const value = sessionStorage.getItem(key)
    return value === null ? fallback : JSON.parse(value)
  } catch {
    return fallback
  }
}

export function writeSession<T>(key: string, value: T | null) {
  try {
    if (value === null) sessionStorage.removeItem(key)
    else sessionStorage.setItem(key, JSON.stringify(value))
  } catch {
    // The editor remains usable when browser storage is unavailable.
  }
}

export function useSessionState<T>(key: string, fallback: T) {
  const [value, setValue] = useState(() => readSession(key, fallback))
  useLayoutEffect(() => writeSession(key, value), [key, value])
  return [value, setValue] as const
}
