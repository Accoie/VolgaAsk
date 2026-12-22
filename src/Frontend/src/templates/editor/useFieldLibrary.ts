import { fieldKeys } from './documentEdits'
import { useState, useMemo } from 'react'
import { createComponent, updateLibraryComponent, deleteComponent } from '../templateApi'
import type { EditorData, FieldTarget, TemplateField, FormValues, FieldOptions } from '../templateTypes'

export type LibraryDraft = {
  templateFieldOverrides: Record<string, TemplateField>
  componentSearch: string
  target?: FieldTarget
  formValues?: FormValues
}

function indexFields(fields: TemplateField[]) {
  return new Map(fields.map((field) => [field.key, field]))
}

export function useFieldLibrary(initial: EditorData, saved: LibraryDraft | null) {
  const [shared, setShared] = useState(() => indexFields(initial.library_components))
  const [templateFieldOverrides, setOverrides] = useState(saved?.templateFieldOverrides ?? {})
  const [componentSearch, setSearch] = useState(saved?.componentSearch ?? '')
  const [target, setTarget] = useState(saved?.target)
  const [formValues, remember] = useState(saved?.formValues)
  const [pendingDeletion, setPendingDeletion] = useState<TemplateField>()
  const [deleting, setDeleting] = useState(false)
  const { local, labels } = useMemo(
    () => resolveTemplateFields(initial, shared, templateFieldOverrides),
    [initial, shared, templateFieldOverrides]
  )
  const query = componentSearch.trim().toLocaleLowerCase()
  const visible = useMemo(
    () =>
      Array.from(shared.values()).filter((field) =>
        [field.label, field.key, field.question].join(' ').toLocaleLowerCase().includes(query)
      ),
    [query, shared]
  )
  function edit(next?: FieldTarget) {
    setTarget(next)
    remember(undefined)
  }
  const actions = createFieldCommands({ target, setShared, setOverrides, edit, setDeleting, setPendingDeletion })
  const draft = { templateFieldOverrides, componentSearch, target, formValues }
  const selectedField = resolveField(target, shared, local)
  return {
    draft,
    local,
    labels,
    visible,
    selectedField,
    setSearch,
    edit,
    remember,
    pendingDeletion,
    setPendingDeletion,
    deleting,
    ...actions,
  }
}

function resolveField(
  target: FieldTarget | undefined,
  shared: Map<string, TemplateField>,
  local: Map<string, TemplateField>
) {
  if (!target || target.scope === 'new') return
  if (target.scope === 'library') return shared.get(target.key)
  return local.get(target.key)
}

type Update<T> = (update: (current: T) => T) => void
type FieldActions = {
  target?: FieldTarget
  setShared: Update<Map<string, TemplateField>>
  setOverrides: Update<Record<string, TemplateField>>
  edit: () => void
  setDeleting: (value: boolean) => void
  setPendingDeletion: (field?: TemplateField) => void
}

function createFieldCommands({ target, setShared, setOverrides, edit, setDeleting, setPendingDeletion }: FieldActions) {
  async function saveField(options: FieldOptions) {
    if (!target) return
    if (target.scope === 'template') {
      const key = target.key
      setOverrides((current) => ({ ...current, [key]: { ...options, key } }))
    } else {
      const field =
        target.scope === 'new' ? await createComponent(options) : await updateLibraryComponent(target.key, options)
      setShared((current) => new Map(current).set(field.key, field))
    }
    edit()
  }
  async function removeField(field: TemplateField) {
    setDeleting(true)
    try {
      await deleteComponent(field.key)
      setShared((current) => {
        const next = new Map(current)
        next.delete(field.key)
        return next
      })
      setOverrides((current) => {
        const next = { ...current }
        delete next[field.key]
        return next
      })
      setPendingDeletion()
    } finally {
      setDeleting(false)
    }
  }
  return { saveField, removeField }
}

function resolveTemplateFields(
  initial: EditorData,
  shared: Map<string, TemplateField>,
  overrides: LibraryDraft['templateFieldOverrides']
) {
  const bound = fieldKeys(initial.blocks)
  const published = indexFields(initial.components.filter((field) => bound.has(field.key)))
  const local = new Map<string, TemplateField>()
  const labels = new Map<string, string>()
  for (const [key, field] of shared) {
    const effective = overrides[key] ?? published.get(key) ?? field
    local.set(key, effective)
    labels.set(key, effective.label)
  }
  return { local, labels }
}
