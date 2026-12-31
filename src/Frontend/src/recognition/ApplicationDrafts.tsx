import { createContext, useContext, useState, type ReactNode } from 'react'
import type { PendingApplication } from './recognitionTypes'

function useDraftState() {
  const [rows, setRows] = useState<PendingApplication[]>([])
  return {
    rows,
    add(draft: PendingApplication) {
      setRows((rows) => [draft, ...rows])
    },
    updateFields(id: string, extracted: PendingApplication['extracted']) {
      setRows((rows) => rows.map((row) => row.id === id ? { ...row, extracted } : row))
    },
    remove(id: string) {
      setRows((rows) => rows.filter((row) => row.id !== id))
    },
    clear() {
      setRows([])
    },
  }
}

const DraftContext = createContext<ReturnType<typeof useDraftState> | null>(null)

export function ApplicationDraftProvider({ children }: { children: ReactNode }) {
  const drafts = useDraftState()
  return <DraftContext.Provider value={drafts}>{children}</DraftContext.Provider>
}

export function useApplicationDrafts() {
  const drafts = useContext(DraftContext)
  if (!drafts) throw new Error('Для работы с заявлениями нужен ApplicationDraftProvider.')
  return drafts
}
