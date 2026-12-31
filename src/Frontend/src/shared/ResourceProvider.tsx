import { createContext, useContext, useState, type ReactNode } from 'react'
import { createResourceStore } from './resourceStore'

const ResourceContext = createContext<ReturnType<typeof createResourceStore> | null>(null)

export function ResourceProvider({ children }: { children: ReactNode }) {
  const [resources] = useState(createResourceStore)
  return <ResourceContext.Provider value={resources}>{children}</ResourceContext.Provider>
}

export function useResources() {
  const resources = useContext(ResourceContext)
  const [fallback] = useState(() => resources ?? createResourceStore())
  return resources ?? fallback
}
