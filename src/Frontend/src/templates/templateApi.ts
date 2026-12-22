import { requestJson, buildPostOptions, buildPutOptions, downloadBlob } from '../shared/http/client'
import type { TemplateEditorData, FieldOptions, TemplateChanges, TemplateField } from './templateTypes'

export const templatesPath = 'templates'
export const portalPath = templatesPath + '/catalog'
const componentsPath = templatesPath + '/components'

export function buildEditorPath(id: string) {
  return `templates/${id}/editor`
}
export function fetchTemplateEditor(id: string) {
  return requestJson<TemplateEditorData>(buildEditorPath(id))
}
export function importTemplate(id: string) {
  return requestJson<{ id: string }>(`${portalPath}/${id}/import`, buildPostOptions())
}
export function uploadTemplate(body: FormData) {
  return requestJson<{ id: string }>('templates/upload', { method: 'POST', body })
}
export function deleteTemplate(id: string) {
  return requestJson(`templates/${id}`, { method: 'DELETE' })
}

export function previewTemplate(id: string, changes: TemplateChanges, signal?: AbortSignal) {
  return downloadBlob(`templates/${id}/preview`, { ...buildPostOptions(changes), signal })
}
export function loadTemplateLayout(id: string, changes: TemplateChanges, signal: AbortSignal) {
  return downloadBlob(`templates/${id}/layout`, { ...buildPostOptions(changes), signal })
}
export function publishTemplate(id: string, changes: TemplateChanges) {
  return requestJson(`templates/${id}/publish`, buildPostOptions(changes))
}
export function createComponent(options: FieldOptions) {
  return requestJson<TemplateField>(componentsPath, buildPostOptions(options))
}
export function updateLibraryComponent(key: string, options: FieldOptions) {
  return requestJson<TemplateField>(`${componentsPath}/${key}`, buildPutOptions(options))
}
export function deleteComponent(key: string) {
  return requestJson(`${componentsPath}/${key}`, { method: 'DELETE' })
}
