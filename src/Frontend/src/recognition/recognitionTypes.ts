import { type FieldType } from '../templates/fieldTypes'

export type ApplicationFieldValue = string | number | null
export type ApplicationField = { key: string; label?: string; type: FieldType; required: boolean; options: string[] }
export type FieldExtraction = {
  template_id: string
  revision: number
  fields: ApplicationField[]
  values: Record<string, ApplicationFieldValue>
  errors: Record<string, string>
  notice: string
  source_lines?: Record<string, number[]>
}
export type SavedApplicationField = { key: string; caption: string; value: ApplicationFieldValue }
export type SavedApplicationDetails = {
  id: string
  title: string
  createdAt: string
  fields: SavedApplicationField[]
  source?: { filename: string; contentType: string; transcript: string } | null
}

export type RecognitionTemplate = { id: string; revision: number; title: string }
export type OcrTextBlock = { text: string; corners: [number, number][] }
export type RecognitionResult = {
  templates: RecognitionTemplate[]
  blocks: OcrTextBlock[]
  extracted: FieldExtraction | null
  notice: string
}
export type PendingApplication = RecognitionResult & { id: string; file: File; createdAt: string }
export type ApplicationSummary = { id: string; title: string; createdAt: string; applicant?: string }

export function formatFieldValue(value: ApplicationFieldValue): string {
  return value == null ? '' : String(value)
}

export type ApplicationScreen = 'list' | 'upload' | 'review' | 'saved'
export type ArchiveFilter = 'all' | 'pending' | 'saved'
export type ApplicationEntry = ApplicationSummary & { pending: boolean }
