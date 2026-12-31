import { useInfiniteQuery } from '@tanstack/react-query'
import { errorMessage } from '../shared/http/errors'
import { useInvalidateResources } from '../shared/queryClient'
import { searchDelayMs } from '../shared/useResource'
import { waitForInput } from '../shared/usePolling'
import { buildArchivePath, fetchApplicationArchive } from './recognitionApi'

export function useApplicationArchive(query: string, enabled: boolean) {
  const invalidate = useInvalidateResources()
  const archive = useInfiniteQuery({
    queryKey: ['applications', 'archive', query],
    enabled,
    initialPageParam: 0,
    queryFn: async ({ pageParam, signal }) => {
      if (query && pageParam === 0) await waitForInput(searchDelayMs, signal)
      return fetchApplicationArchive(buildArchivePath(query, pageParam), signal)
    },
    getNextPageParam: ({ rows, total }, _pages, offset) => {
      const next = offset + rows.length
      if (rows.length && next < total) return next
    },
  })

  return {
    records: archive.data?.pages.flatMap((page) => page.rows) ?? [],
    total: archive.data?.pages[0]?.total ?? 0,
    hasNextPage: archive.hasNextPage,
    loading: archive.isLoading || archive.isFetchingNextPage,
    error: archive.error ? errorMessage(archive.error) : '',
    refresh: () => invalidate('applications'),
    loadMore: () => void archive.fetchNextPage(),
  }
}
