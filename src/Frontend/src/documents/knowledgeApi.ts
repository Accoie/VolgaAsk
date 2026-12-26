import { requestJson, buildPostOptions } from '../shared/http/client'
import type { KnowledgeCatalog, DocumentTitle, KnowledgeSection } from './knowledgeTypes'

export const pageSize = 30
export function buildCatalogPath(section: KnowledgeSection, search: string, offset: number) {
  const params = new URLSearchParams({ section, search, offset: String(offset), limit: String(pageSize) })
  return 'kb/browse?' + params
}
export function fetchKnowledgeCatalog(path: string, signal: AbortSignal) {
  return requestJson<KnowledgeCatalog>(path, { signal })
}
export function refreshPortalCatalog() {
  return requestJson('kb/catalog/refresh', buildPostOptions())
}
export function fetchAmendmentTargets(offset: number, signal: AbortSignal) {
  return requestJson<DocumentTitle[]>(`kb/targets?offset=${offset}&limit=${pageSize}`, { signal })
}
export function uploadDocument(body: FormData) {
  const date = body.get('date')
  if (typeof date === 'string') body.set('effectiveDate', date)
  return requestJson('kb/upload', { method: 'POST', body })
}
export function importPortalDocument(catalogDocumentId: string, form: FormData) {
  const date = form.get('date') || null
  const targetIds = form.getAll('targetIds')
  return requestJson('kb/import', buildPostOptions({ catalogDocumentId, date, effectiveDate: date, targetIds }))
}
export function updatePortalDocument(catalogDocumentId: string, replacesId: string, expectedChecksum: string) {
  return requestJson('kb/import', buildPostOptions({ catalogDocumentId, replacesId, expectedChecksum }))
}
export function deleteDocument(id: string) {
  return requestJson(`kb/documents/${id}`, { method: 'DELETE' })
}
