import { useEffect, useState } from 'react'
import { searchDelayMs } from '../shared/useResource'
import { errorMessage } from '../shared/http/errors'
import type { Listing } from './recognitionTypes'
import { fetchArchive } from './recognitionApi'

type ArchivePage = { rows: Listing[]; total: number; query: string }

export function useApplicationArchive(query: string, enabled: boolean) {
  const [page, setPage] = useState<ArchivePage>()
  const [offset, setOffset] = useState(0)
  const [revision, setRevision] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const current = page?.query === query ? page : undefined
  const start = current ? offset : 0
  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    const { signal } = controller
    setLoading(true)
    setError('')
    async function load() {
      try {
        const { rows, total } = await fetchArchive(query, start, signal)
        if (signal.aborted) return
        setPage((previous) => appendPage(previous, { query, rows, total }, start))
        setOffset(start)
      } catch (error) {
        if (!signal.aborted) setError(errorMessage(error))
      } finally {
        if (!signal.aborted) setLoading(false)
      }
    }
    const timer = window.setTimeout(load, query && !start ? searchDelayMs : 0)
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [query, enabled, start, revision])
  function refresh() {
    setPage(undefined)
    setOffset(0)
    setRevision((value) => value + 1)
  }
  const records = current?.rows ?? []
  const total = current?.total ?? 0
  return {
    records,
    total,
    hasNextPage: records.length < total,
    loading: enabled && loading,
    error: enabled ? error : '',
    refresh,
    loadMore: () => setOffset(records.length),
  }
}

function appendPage(previous: ArchivePage | undefined, page: ArchivePage, start: number) {
  if (!start || previous?.query !== page.query) return page
  return { ...page, rows: [...previous.rows.slice(0, start), ...page.rows] }
}
