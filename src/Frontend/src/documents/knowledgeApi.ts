import { api, post } from '../shared/http/client'
import type { Catalog, DocumentTitle, KnowledgeSection } from './knowledgeTypes'

export const pageSize = 30
export function catalogPath(section: KnowledgeSection, search: string, offset: number) {
  const params = new URLSearchParams({ section, search, offset: String(offset), limit: String(pageSize) })
  return 'kb/browse?' + params
}
export function fetchCatalog(path: string, signal: AbortSignal) {
  return api<Catalog>(path, { signal })
}
export function fetchAmendmentTargets(offset: number, signal: AbortSignal) {
  return api<DocumentTitle[]>(`kb/targets?offset=${offset}&limit=${pageSize}`, { signal })
}
export function uploadDocument(body: FormData) {
  const date = body.get('date')
  if (typeof date === 'string') body.set('effectiveDate', date)
  return api('kb/upload', { method: 'POST', body })
}
export function importDocument(catalogId: string, form: FormData) {
  const date = form.get('date') || null
  const targetIds = form.getAll('targetIds')
  return api('kb/import', post({ catalogId, date, effectiveDate: date, targetIds }))
}
export function deleteDocument(id: string) {
  return api(`kb/documents/${id}`, { method: 'DELETE' })
}
