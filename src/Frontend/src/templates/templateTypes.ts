import type { FieldType } from './fieldTypes'
import type { WordEdit } from './editor/wordTypes'
type Constraints = { min?: number; max?: number; pattern?: string }
export type ProfileSource = { key: string; label: string; type: FieldType }
export type TemplateField = {
  key: string
  profile_key?: string | null
  label: string
  required: boolean
  question?: string
  type: FieldType
  constraints?: Constraints
  options?: string[]
}
type Block = { text: string; align?: string }
export type EditorData = {
  id: string
  title: string
  filename: string
  revision: number
  blocks: Block[]
  components: TemplateField[]
  library_components: TemplateField[]
  profile_sources: ProfileSource[]
}

export type FieldOptions = Omit<TemplateField, 'key'>
export type FormValues = Record<string, string>

export type TemplateChanges = { title: string; revision: number; edits: WordEdit[]; fields?: TemplateField[] }
export type FieldTarget = { scope: 'new' } | { scope: 'template' | 'library'; key: string }
export type Template = Pick<EditorData, 'id' | 'title' | 'filename' | 'revision'>
export type Source = { id: string; title: string; filename: string; url: string; template?: string }
