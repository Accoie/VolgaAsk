import { useRef, useEffect, useState } from 'react'
import { DocumentAction } from '../documents/DocumentList'
import { errorMessage } from '../shared/http/errors'
import { WorkspaceIcon } from '../shared/WorkspaceIcon'
import { ComponentForm } from './ComponentForm'
import type { TemplateField, ProfileSource, FieldOptions, FieldTarget, TemplateFormValues } from './templateTypes'
import type { useFieldLibrary } from './editor/useFieldLibrary'

type FieldLibrary = ReturnType<typeof useFieldLibrary>
type FieldPanelProps = {
  library: FieldLibrary
  sources: ProfileSource[]
  usedComponentKeys: Set<string>
  onInsertField?: (key: string) => void
}

export function FieldPanel(props: FieldPanelProps) {
  const { target } = props.library.draft
  return (
    <section className="component-panel">
      {target ? (
        <FieldEditor {...props} target={target} />
      ) : (
        <>
          <div className="field-panel-heading">
            <h2>Поля документа</h2>
            <button type="button" onClick={() => props.library.selectFieldTarget({ scope: 'new' })}>
              <WorkspaceIcon name="plus" /> Добавить поле
            </button>
          </div>
          <p>
            Нажмите на поле для настройки. Чтобы вставить компонент, поставьте курсор или выделите текст в документе.
          </p>
          <ComponentLibrary {...props} />
        </>
      )}
    </section>
  )
}

const submitLabels = {
  new: 'Создать в библиотеке',
  template: 'Применить к шаблону',
  library: 'Сохранить в библиотеке',
}

type FieldEditorProps = FieldPanelProps & { target: FieldTarget }

function FieldEditor(props: FieldEditorProps) {
  const { library, target, sources } = props
  const { draft, selectedField, selectFieldTarget, setFormValues } = library
  const [saving, setSaving] = useState(false)
  const [resetCount, setResetCount] = useState(0)
  const shared = target.scope === 'template' && library.shared.get(target.key)

  async function save(options: FieldOptions) {
    setSaving(true)
    try {
      await library.saveField(options)
    } finally {
      setSaving(false)
    }
  }

  function restoreDefaults() {
    if (!shared) return
    setFormValues(fieldFormValues(shared))
    setResetCount((count) => count + 1)
  }

  return (
    <>
      <h2>{selectedField?.label ?? 'Новый компонент'}</h2>
      <FieldScope {...props} saving={saving} />
      {shared && (
        <button type="button" className="restore-field" disabled={saving} onClick={restoreDefaults}>
          <WorkspaceIcon name="refresh" /> Вернуть настройки библиотеки
        </button>
      )}
      <ComponentForm
        key={target.scope + resetCount}
        sources={sources}
        initial={selectedField}
        busy={saving}
        submitLabel={submitLabels[target.scope]}
        onSave={save}
        values={draft.formValues}
        onDraftChange={setFormValues}
        onCancel={() => selectFieldTarget()}
      />
    </>
  )
}

function FieldScope({ target, usedComponentKeys, library, saving }: FieldEditorProps & { saving: boolean }) {
  if (target.scope === 'new') return <p>Компонент будет доступен в библиотеке для всех шаблонов.</p>
  const local = target.scope === 'template'
  const bound = usedComponentKeys.has(target.key)
  return (
    <div className="field-scope">
      <div className="field-scope-options" role="group" aria-label="Где изменить компонент">
        <button
          type="button"
          aria-pressed={local}
          disabled={saving || !bound}
          onClick={local ? undefined : library.switchScope}
        >
          <WorkspaceIcon name="doc" /> Этот шаблон
        </button>
        <button type="button" aria-pressed={!local} disabled={saving} onClick={local ? library.switchScope : undefined}>
          <WorkspaceIcon name="folder" /> Библиотека
        </button>
      </div>
      <p>
        {local
          ? 'Изменения коснутся только этого шаблона и вступят в силу после публикации.'
          : 'Настройки сохранятся сразу для новых полей. Уже опубликованные шаблоны не изменятся.'}
      </p>
      {!bound && <p>Для локальной настройки сначала вставьте компонент в документ.</p>}
      {library.draft.otherScopeValues && (
        <small role="status">На другой вкладке остались несохранённые изменения.</small>
      )}
    </div>
  )
}

function fieldFormValues(field: TemplateField): TemplateFormValues {
  const values: TemplateFormValues = {
    label: field.label,
    type: field.type,
    description: field.description ?? '',
    profile_key: field.profile_key ?? '',
    min: String(field.constraints?.min ?? ''),
    max: String(field.constraints?.max ?? ''),
    pattern: field.constraints?.pattern ?? '',
    options: field.options?.join('\n') ?? '',
  }
  if (field.required) values.required = 'on'
  return values
}

function isCustomized(field: TemplateField, shared?: TemplateField) {
  if (!shared || field.required !== shared.required) return true
  const defaults = fieldFormValues(shared)
  return Object.entries(fieldFormValues(field)).some(([name, value]) => defaults[name] !== value)
}

function ComponentLibrary({ library, usedComponentKeys, onInsertField }: FieldPanelProps) {
  const { visible, local, pendingDeletion, deleting, selectFieldTarget, setPendingDeletion, removeField } = library
  return (
    <>
      {pendingDeletion && (
        <DeleteComponentDialog
          field={pendingDeletion}
          pending={deleting}
          onRemoveComponent={removeField}
          onCancel={() => setPendingDeletion(undefined)}
        />
      )}
      {usedComponentKeys.size > 0 && <BoundFields keys={usedComponentKeys} library={library} />}
      <label className="component-search">
        Библиотека компонентов
        <input
          type="search"
          placeholder="По названию, пояснению или ключу"
          value={library.draft.componentSearch}
          onChange={(event) => library.setComponentSearch(event.target.value)}
        />
      </label>
      <div className="component-list">
        {!visible.length && <p>{local.size ? 'Компоненты не найдены.' : 'Компонентов пока нет.'}</p>}
        {visible.map((field) => (
          <ComponentRow
            key={field.key}
            field={field}
            onInsertField={onInsertField}
            bound={usedComponentKeys.has(field.key)}
            onEditField={() => selectFieldTarget({ scope: 'library', key: field.key })}
            onRemoveComponent={() => setPendingDeletion(field)}
          />
        ))}
      </div>
    </>
  )
}

type ComponentRowProps = {
  field: TemplateField
  onInsertField?: FieldPanelProps['onInsertField']
  bound: boolean
  onEditField: () => void
  onRemoveComponent: () => void
}

function ComponentRow({ field, onInsertField, bound, onEditField, onRemoveComponent }: ComponentRowProps) {
  return (
    <div className="component-row">
      <button
        disabled={!onInsertField}
        onMouseDown={(event) => event.preventDefault()}
        onClick={() => onInsertField?.(field.key)}
      >
        <span>
          {field.label}
          <small>{field.required ? 'Обязательное' : 'Необязательное'}</small>
        </span>
        <b>＋</b>
      </button>
      <button
        className="configure-field"
        title="Настроить компонент в библиотеке"
        aria-label={'Настроить поле «' + field.label + '» в библиотеке'}
        onClick={onEditField}
      >
        ⚙
      </button>
      <div className="document-title-actions">
        <DocumentAction
          icon="delete"
          label={bound ? 'Сначала уберите компонент из шаблона' : 'Удалить «' + field.label + '»'}
          disabled={bound}
          onClick={onRemoveComponent}
        />
      </div>
    </div>
  )
}
function DeleteComponentDialog({
  field,
  pending,
  onRemoveComponent,
  onCancel,
}: {
  field: TemplateField
  pending: boolean
  onRemoveComponent: (field: TemplateField) => Promise<void>
  onCancel: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  async function confirmComponentDeletion() {
    setError('')
    try {
      await onRemoveComponent(field)
    } catch (failure) {
      setError(errorMessage(failure))
    }
  }

  return (
    <dialog
      className="delete-dialog"
      ref={dialog}
      aria-labelledby="delete-component-title"
      onCancel={(event) => {
        if (pending) event.preventDefault()
        else onCancel()
      }}
    >
      <h2 id="delete-component-title">Удалить компонент?</h2>
      <p>«{field.label}» исчезнет из библиотеки компонентов.</p>
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button type="button" disabled={pending} onClick={onCancel}>
          Отмена
        </button>
        <button type="button" className="danger" disabled={pending} onClick={confirmComponentDeletion}>
          {pending ? 'Удаляю…' : 'Удалить'}
        </button>
      </div>
    </dialog>
  )
}

function BoundFields({ keys: usedComponentKeys, library }: { keys: Set<string>; library: FieldLibrary }) {
  const { local, selectFieldTarget } = library
  return (
    <div className="bound-fields">
      {Array.from(usedComponentKeys).map((key) => {
        const field = local.get(key)
        if (!field) return null
        return (
          <button key={key} onClick={() => selectFieldTarget({ scope: 'template', key })}>
            <span>
              {field.label}
              {field.required && ' *'}
            </span>
            <small>{isCustomized(field, library.shared.get(key)) ? 'Свои настройки' : 'Из библиотеки'}</small>
            <WorkspaceIcon name="next" />
          </button>
        )
      })}
    </div>
  )
}
