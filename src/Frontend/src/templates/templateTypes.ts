import type { FieldType } from './fieldTypes'
import type { WordEdit } from './editor/wordTypes'
type TemplateFieldConstraints = { min?: number; max?: number; pattern?: string }
export type ProfileSource = { key: string; label: string; type: FieldType }
export type TemplateField = {
  key: string
  profile_key?: string | null
  label: string
  required: boolean
  description?: string
  type: FieldType
  constraints?: TemplateFieldConstraints
  options?: string[]
}
type TemplateParagraph = { text: string; align?: string }
export type TemplateEditorData = {
  id: string
  title: string
  filename: string
  revision: number
  blocks: TemplateParagraph[]
  components: TemplateField[]
  library_components: TemplateField[]
  profile_sources: ProfileSource[]
}

export type FieldOptions = Omit<TemplateField, 'key'>
export type TemplateFormValues = Record<string, string>

export type TemplateChanges = { title: string; revision: number; edits: WordEdit[]; fields?: TemplateField[] }
export type FieldTarget = { scope: 'new' } | { scope: 'template' | 'library'; key: string }
export type TemplateSummary = Pick<TemplateEditorData, 'id' | 'title' | 'filename' | 'revision'>
export type PortalTemplate = { id: string; title: string; filename: string; url: string; template?: string }
