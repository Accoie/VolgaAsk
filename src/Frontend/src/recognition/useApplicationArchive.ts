import { useState } from 'react'
import { searchDelayMs } from '../shared/useResource'
import { usePolling } from '../shared/usePolling'
import { buildArchivePath, fetchApplicationArchive } from './recognitionApi'
import type { ApplicationSummary } from './recognitionTypes'

type PreviousPages = { query: string; rows: ApplicationSummary[]; total: number }

export function useApplicationArchive(query: string, enabled: boolean) {
  const [previous, setPrevious] = useState<PreviousPages>()
  const prefix = previous?.query === query ? previous : undefined
  const offset = prefix?.rows.length ?? 0
  const page = usePolling({
    group: 'applications',
    path: enabled ? buildArchivePath(query, offset) : null,
    load: fetchApplicationArchive,
    delayMs: query && !offset ? searchDelayMs : 0,
  })
  const { records, total } = combinePages(prefix, page.value)

  function refresh() {
    setPrevious(undefined)
    page.reload()
  }

  return {
    records,
    total,
    hasNextPage: records.length < total,
    loading: page.loading,
    error: page.error ?? '',
    refresh,
    loadMore: () => setPrevious({ query, rows: records, total }),
  }
}

function combinePages(previous?: PreviousPages, current?: Awaited<ReturnType<typeof fetchApplicationArchive>>) {
  const records = [...(previous?.rows ?? []), ...(current?.rows ?? [])]
  const total = current?.total ?? previous?.total ?? 0
  return { records, total }
}
