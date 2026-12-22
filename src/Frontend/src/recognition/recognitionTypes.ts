import { type FieldType } from '../templates/fieldTypes'

export type Value = string | number | null
export type Field = { key: string; label?: string; type: FieldType; required: boolean; options: string[] }
export type Extraction = {
  template_id: string
  revision: number
  fields: Field[]
  values: Record<string, Value>
  errors: Record<string, string>
  notice: string
  source_lines?: Record<string, number[]>
}
export type DisplayField = { key: string; caption: string; value: Value }
export type SavedDetails = {
  id: string
  title: string
  createdAt: string
  fields: DisplayField[]
  source?: { filename: string; contentType: string; transcript: string } | null
}

export type Template = { id: string; revision: number; title: string }
export type TextBlock = { text: string; corners: [number, number][] }
export type Recognition = { templates: Template[]; blocks: TextBlock[]; extracted: Extraction | null; notice: string }
export type PendingApplication = Recognition & { id: string; file: File; createdAt: string }
export type Listing = { id: string; title: string; createdAt: string; applicant?: string }

export function display(value: Value): string {
  return value == null ? '' : String(value)
}

export type Screen = 'list' | 'upload' | 'review' | 'saved'
export type ArchiveFilter = 'all' | 'pending' | 'saved'
export type ApplicationEntry = Listing & { pending: boolean }
