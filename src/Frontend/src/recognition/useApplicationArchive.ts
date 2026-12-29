import { useEffect, useMemo, useState } from 'react'
import { searchDelayMs } from '../shared/useResource'
import { errorMessage } from '../shared/http/errors'
import type { ApplicationSummary } from './recognitionTypes'
import { fetchApplicationArchive } from './recognitionApi'

type ApplicationArchivePage = { rows: ApplicationSummary[]; total: number; query: string }

type ArchiveRequest = { query: string; start: number; revision: number; enabled: boolean }

export function useApplicationArchive(query: string, enabled: boolean) {
  const [page, setPage] = useState<ApplicationArchivePage>()
  const [offset, setOffset] = useState(0)
  const [revision, setRevision] = useState(0)
  const [completed, setCompleted] = useState<{ request: ArchiveRequest; error?: string }>()
  const current = page?.query === query ? page : undefined
  const start = current ? offset : 0
  const request = useMemo(() => ({ query, start, revision, enabled }), [query, start, revision, enabled])
  const loading = completed?.request !== request
  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    const { signal } = controller
    async function loadArchivePage() {
      try {
        const { rows, total } = await fetchApplicationArchive(query, start, signal)
        if (signal.aborted) return
        setPage((previous) => appendArchivePage(previous, { query, rows, total }, start))
        setOffset(start)
        setCompleted({ request })
      } catch (error) {
        if (!signal.aborted) setCompleted({ request, error: errorMessage(error) })
      }
    }
    const timer = window.setTimeout(loadArchivePage, query && !start ? searchDelayMs : 0)
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [query, enabled, start, request])
  function refresh() {
    setPage(undefined)
    setOffset(0)
    setRevision((value) => value + 1)
  }
  const records = current?.rows ?? []
  return {
    ...archiveStatus(current, enabled, loading, completed?.error),
    records,
    refresh,
    loadMore: () => setOffset(records.length),
  }
}

function appendArchivePage(previous: ApplicationArchivePage | undefined, page: ApplicationArchivePage, start: number) {
  if (!start || previous?.query !== page.query) return page
  return { ...page, rows: [...previous.rows.slice(0, start), ...page.rows] }
}

function archiveStatus(page: ApplicationArchivePage | undefined, enabled: boolean, loading: boolean, error = '') {
  const total = page?.total ?? 0
  return {
    total,
    hasNextPage: !!page && page.rows.length < total,
    loading: enabled && loading,
    error: enabled && !loading ? error : '',
  }
}
