import { api, post, request } from '../shared/http/client'
import type { Listing, Recognition, Extraction, PendingApplication, Template } from './recognitionTypes'

const archiveLimit = 40
export function applicationPath(id: string) {
  return 'applications/' + id
}
export function deleteApplication(id: string) {
  return api(applicationPath(id), { method: 'DELETE' })
}
export function clearArchive() {
  return api('applications', { method: 'DELETE' })
}

export async function fetchArchive(search: string, offset: number, signal: AbortSignal) {
  const params = new URLSearchParams({ offset: String(offset), limit: String(archiveLimit) })
  if (search) {
    params.set('search', search)
    params.set('utcOffsetMinutes', String(-new Date().getTimezoneOffset()))
  }
  const response = await request('applications?' + params, { signal })
  const rows: Listing[] = await response.json()
  const total = Number(response.headers.get('X-Total-Count') ?? rows.length)
  return { rows, total }
}

export function extractFields(template: Template, text: string, signal: AbortSignal) {
  const input = { template_id: template.id, revision: template.revision, text }
  return api<Extraction>('recognition/extract', { ...post(input), signal })
}

function fieldValues({ template_id, revision, values }: Extraction) {
  return { template_id, revision, values }
}
export function validateFields(draft: Extraction, signal: AbortSignal) {
  return api<Extraction>('recognition/validate', { ...post(fieldValues(draft)), signal })
}
type SaveResult = { id: string; errors?: never } | { id?: never; errors: Record<string, string> }
export function saveApplication(
  application: PendingApplication,
  draft: Extraction,
  transcript: string,
  signal: AbortSignal
) {
  const body = new FormData()
  body.append('file', application.file)
  body.append('fields', JSON.stringify(fieldValues(draft)))
  body.append('transcript', transcript)
  return api<SaveResult>(`recognition/${application.id}/source`, { body, method: 'PUT', signal })
}
export function recognizeFile(file: File, signal: AbortSignal) {
  return api<Recognition>('recognition', {
    method: 'POST',
    headers: { 'Content-Type': file.type },
    body: file,
    signal,
  })
}
