import { requestJson, buildPostOptions, requestApiResponse } from '../shared/http/client'
import type {
  ApplicationSummary,
  RecognitionResult,
  FieldExtraction,
  PendingApplication,
  RecognitionTemplate,
} from './recognitionTypes'

const archiveLimit = 40
export function buildApplicationPath(id: string) {
  return 'applications/' + id
}
export function deleteApplication(id: string) {
  return requestJson(buildApplicationPath(id), { method: 'DELETE' })
}
export function clearApplicationArchive() {
  return requestJson('applications', { method: 'DELETE' })
}

export function buildArchivePath(search: string, offset: number) {
  const params = new URLSearchParams({ offset: String(offset), limit: String(archiveLimit) })
  if (search) {
    params.set('search', search)
    params.set('utcOffsetMinutes', String(-new Date().getTimezoneOffset()))
  }
  return 'applications?' + params
}

export async function fetchApplicationArchive(path: string, signal: AbortSignal) {
  const response = await requestApiResponse(path, { signal })
  const rows: ApplicationSummary[] = await response.json()
  const total = Number(response.headers.get('X-Total-Count') ?? rows.length)
  return { rows, total }
}

export function extractFields(template: RecognitionTemplate, text: string, signal: AbortSignal) {
  const input = { template_id: template.id, revision: template.revision, text }
  return requestJson<FieldExtraction>('recognition/extract', { ...buildPostOptions(input), signal })
}

function buildFieldPayload({ template_id, revision, values }: FieldExtraction) {
  return { template_id, revision, values }
}
export function validateFields(draft: FieldExtraction, signal: AbortSignal) {
  return requestJson<FieldExtraction>('recognition/validate', { ...buildPostOptions(buildFieldPayload(draft)), signal })
}
type SaveApplicationResult = { id: string; errors?: never } | { id?: never; errors: Record<string, string> }
export function saveApplication(
  application: PendingApplication,
  draft: FieldExtraction,
  transcript: string,
  signal: AbortSignal
) {
  const body = new FormData()
  body.append('file', application.file)
  body.append('fields', JSON.stringify(buildFieldPayload(draft)))
  body.append('transcript', transcript)
  return requestJson<SaveApplicationResult>(`recognition/${application.id}/source`, { body, method: 'PUT', signal })
}
export function recognizeFile(file: File, signal: AbortSignal) {
  return requestJson<RecognitionResult>('recognition', {
    method: 'POST',
    headers: { 'Content-Type': file.type },
    body: file,
    signal,
  })
}
