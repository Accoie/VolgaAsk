import { QueryClient, useQueryClient } from '@tanstack/react-query'

export type ResourceGroup = 'accounts' | 'profile' | 'knowledge' | 'templates' | 'applications' | 'suggestions'
export const freshnessMs = 30_000
const previewLifetimeMs = 60_000

export function createQueryClient() {
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: freshnessMs,
        retry: false,
        refetchOnWindowFocus: false,
      },
    },
  })
  client.setQueryDefaults(['templates', 'preview'], { gcTime: previewLifetimeMs })
  return client
}

export function useInvalidateResources() {
  const client = useQueryClient()
  return (...groups: ResourceGroup[]) => {
    for (const group of groups) {
      const queryKey = [group]
      client.removeQueries({ queryKey, type: 'inactive' })
      void client.invalidateQueries({ queryKey })
    }
  }
}
