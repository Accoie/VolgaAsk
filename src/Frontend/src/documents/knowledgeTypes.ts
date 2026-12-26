export type DocumentTitle = { id: string; title: string; filename: string }
export type LibraryDocumentEntry = DocumentTitle & {
  fromPortal: false
  catalogDocumentId?: string
  updateChecksum?: string
  date?: string
  effectiveDate?: string
  targetTitles: string[]
  status: string
  errorCode?: string
}
export type PortalDocumentEntry = DocumentTitle & { fromPortal: true; canImport: boolean; otherCopy: boolean }
export type KnowledgeCatalog = {
  hasPending: boolean
  items: (LibraryDocumentEntry | PortalDocumentEntry)[]
  libraryCount: number
  portalCount: number
  sync?: { refreshed?: string; error?: string }
}
export type KnowledgeSection = 'library' | 'portal' | 'all'
