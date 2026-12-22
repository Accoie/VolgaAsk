import { useRef, useEffect, useState } from 'react'
import { DocumentAction } from '../documents/DocumentList'
import { errorMessage } from '../shared/http/errors'
import { ComponentForm } from './ComponentForm'
import type { TemplateField, ProfileSource } from './templateTypes'
import type { useFieldLibrary } from './editor/useFieldLibrary'

type FieldLibrary = ReturnType<typeof useFieldLibrary>
type FieldPanelProps = {
  library: FieldLibrary
  sources: ProfileSource[]
  usedComponentKeys: Set<string>
  onInsertField?: (key: string) => void
}

export function FieldPanel(props: FieldPanelProps) {
  const { library, sources } = props
  const { draft, selectFieldTarget, selectedField, saveField, setFormValues } = library
  return (
    <section className="component-panel">
      <h2>Поля документа</h2>
      <p>
        Нажмите на поле в документе для настройки. Чтобы вставить поле, поставьте курсор или выделите текст и выберите
        компонент ниже.
      </p>
      {draft.target ? (
        <>
          {draft.target.scope !== 'new' && (
            <p>{draft.target.scope === 'template' ? 'Настройки для этого шаблона' : 'Настройки в библиотеке'}</p>
          )}
          <ComponentForm
            sources={sources}
            initial={selectedField}
            onSave={saveField}
            values={draft.formValues}
            onDraftChange={setFormValues}
            onCancel={() => selectFieldTarget()}
          />
        </>
      ) : (
        <ComponentLibrary {...props} />
      )}
    </section>
  )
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
      <button onClick={() => selectFieldTarget({ scope: 'new' })}>＋ Добавить поле</button>
      <label className="component-search">
        Библиотека компонентов
        <input
          type="search"
          placeholder="По названию или ключу"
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
            {field.label}
            {field.required && ' *'}
            <span aria-hidden="true">›</span>
          </button>
        )
      })}
    </div>
  )
}
