import { useResources } from '../../shared/ResourceProvider'
import { collectFieldKeys } from './documentEdits'
import { useState, useMemo } from 'react'
import { createComponent, updateLibraryComponent, deleteComponent } from '../templateApi'
import type { TemplateEditorData, FieldTarget, TemplateField, TemplateFormValues, FieldOptions } from '../templateTypes'

export type LibraryDraft = {
  templateFieldOverrides: Record<string, TemplateField>
  componentSearch: string
  target?: FieldTarget
  formValues?: TemplateFormValues
  otherScopeValues?: TemplateFormValues
}

function indexFieldsByKey(fields: TemplateField[]) {
  return new Map(fields.map((field) => [field.key, field]))
}

export function useFieldLibrary(initial: TemplateEditorData, saved: LibraryDraft | null) {
  const [shared, setShared] = useState(() => indexFieldsByKey(initial.library_components))
  const [templateFieldOverrides, setTemplateFieldOverrides] = useState(saved?.templateFieldOverrides ?? {})
  const [componentSearch, setComponentSearch] = useState(saved?.componentSearch ?? '')
  const editor = useFieldEditor(saved)
  const { target, selectFieldTarget } = editor
  const [pendingDeletion, setPendingDeletion] = useState<TemplateField>()
  const [deleting, setDeleting] = useState(false)
  const { local, labels } = useMemo(
    () => resolveTemplateFields(initial, shared, templateFieldOverrides),
    [initial, shared, templateFieldOverrides],
  )
  const query = componentSearch.trim().toLocaleLowerCase()
  const visible = useMemo(
    () =>
      Array.from(shared.values()).filter((field) =>
        [field.label, field.key, field.description].join(' ').toLocaleLowerCase().includes(query),
      ),
    [query, shared],
  )
  const actions = useFieldCommands({
    target,
    setShared,
    setTemplateFieldOverrides,
    selectFieldTarget,
    setDeleting,
    setPendingDeletion,
  })
  const draft = { templateFieldOverrides, componentSearch, target, formValues: editor.formValues,
    otherScopeValues: editor.otherScopeValues }
  const selectedField = resolveField(target, shared, local)
  return {
    draft, local, labels, visible, selectedField, shared, setComponentSearch, selectFieldTarget,
    switchScope: editor.switchScope,
    setFormValues: editor.setFormValues,
    pendingDeletion,
    setPendingDeletion,
    deleting,
    ...actions,
  }
}

function oppositeScope(target: Exclude<FieldTarget, { scope: 'new' }>): FieldTarget {
  return { key: target.key, scope: target.scope === 'template' ? 'library' : 'template' }
}

function resolveField(
  target: FieldTarget | undefined,
  shared: Map<string, TemplateField>,
  local: Map<string, TemplateField>,
) {
  if (!target || target.scope === 'new') return
  if (target.scope === 'library') return shared.get(target.key)
  return local.get(target.key)
}

type StateUpdater<T> = (update: (current: T) => T) => void
type FieldCommandContext = {
  target?: FieldTarget
  setShared: StateUpdater<Map<string, TemplateField>>
  setTemplateFieldOverrides: StateUpdater<Record<string, TemplateField>>
  selectFieldTarget: () => void
  setDeleting: (value: boolean) => void
  setPendingDeletion: (field?: TemplateField) => void
}

function useFieldCommands({
  target,
  setShared,
  setTemplateFieldOverrides,
  selectFieldTarget,
  setDeleting,
  setPendingDeletion,
}: FieldCommandContext) {
  const resources = useResources()
  async function saveField(options: FieldOptions) {
    if (!target) return
    if (target.scope === 'template') {
      const key = target.key
      setTemplateFieldOverrides((current) => ({ ...current, [key]: { ...options, key } }))
    } else {
      const field =
        target.scope === 'new' ? await createComponent(options) : await updateLibraryComponent(target.key, options)
      setShared((current) => new Map(current).set(field.key, field))
      resources.invalidate('templates')
    }
    selectFieldTarget()
  }
  async function removeField(field: TemplateField) {
    setDeleting(true)
    try {
      await deleteComponent(field.key)
      resources.invalidate('templates')
      setShared((current) => {
        const next = new Map(current)
        next.delete(field.key)
        return next
      })
      setTemplateFieldOverrides((current) => {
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
  initial: TemplateEditorData,
  shared: Map<string, TemplateField>,
  overrides: LibraryDraft['templateFieldOverrides'],
) {
  const bound = collectFieldKeys(initial.blocks)
  const published = indexFieldsByKey(initial.components.filter((field) => bound.has(field.key)))
  const local = new Map<string, TemplateField>()
  const labels = new Map<string, string>()
  for (const [key, field] of shared) {
    const effective = overrides[key] ?? published.get(key) ?? field
    local.set(key, effective)
    labels.set(key, effective.label)
  }
  return { local, labels }
}

function useFieldEditor(saved: LibraryDraft | null) {
  const [target, setTarget] = useState(saved?.target)
  const [formValues, setFormValues] = useState(saved?.formValues)
  const [otherScopeValues, setOtherScopeValues] = useState(saved?.otherScopeValues)
  function selectFieldTarget(next?: FieldTarget) {
    if (!next && otherScopeValues && target && target.scope !== 'new') {
      setTarget(oppositeScope(target))
      setFormValues(otherScopeValues)
    } else {
      setTarget(next)
      setFormValues(undefined)
    }
    setOtherScopeValues(undefined)
  }

  function switchScope() {
    if (!target || target.scope === 'new') return
    setTarget(oppositeScope(target))
    setOtherScopeValues(formValues)
    setFormValues(otherScopeValues)
  }

  return { target, selectFieldTarget, formValues, setFormValues, otherScopeValues, switchScope }
}
