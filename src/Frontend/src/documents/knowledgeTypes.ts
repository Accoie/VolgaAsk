export type DocumentTitle = { id: string; title: string; filename: string }
export type Entry = DocumentTitle & {
  fromPortal: false
  date?: string
  effectiveDate?: string
  targetTitles: string[]
  status: string
  errorCode?: string
}
export type Candidate = DocumentTitle & { fromPortal: true; canImport: boolean; otherCopy: boolean }
export type Catalog = {
  hasPending: boolean
  items: (Entry | Candidate)[]
  libraryCount: number
  portalCount: number
  sync?: { error?: string }
}
export type KnowledgeSection = 'library' | 'portal' | 'all'
