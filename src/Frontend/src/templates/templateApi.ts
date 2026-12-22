import { api, post, put, download } from '../shared/http/client'
import type { EditorData, FieldOptions, TemplateChanges, TemplateField } from './templateTypes'

export const templatesPath = 'templates'
export const portalPath = templatesPath + '/catalog'
const componentsPath = templatesPath + '/components'

export function editorPath(id: string) {
  return `templates/${id}/editor`
}
export function fetchEditor(id: string) {
  return api<EditorData>(editorPath(id))
}
export function importTemplate(id: string) {
  return api<{ id: string }>(`${portalPath}/${id}/import`, post())
}
export function uploadTemplate(body: FormData) {
  return api<{ id: string }>('templates/upload', { method: 'POST', body })
}
export function deleteTemplate(id: string) {
  return api(`templates/${id}`, { method: 'DELETE' })
}

export function previewTemplate(id: string, changes: TemplateChanges, signal?: AbortSignal) {
  return download(`templates/${id}/preview`, { ...post(changes), signal })
}
export function loadLayout(id: string, changes: TemplateChanges, signal: AbortSignal) {
  return download(`templates/${id}/layout`, { ...post(changes), signal })
}
export function publishTemplate(id: string, changes: TemplateChanges) {
  return api(`templates/${id}/publish`, post(changes))
}
export function createComponent(options: FieldOptions) {
  return api<TemplateField>(componentsPath, post(options))
}
export function updateLibraryComponent(key: string, options: FieldOptions) {
  return api<TemplateField>(`${componentsPath}/${key}`, put(options))
}
export function deleteComponent(key: string) {
  return api(`${componentsPath}/${key}`, { method: 'DELETE' })
}
