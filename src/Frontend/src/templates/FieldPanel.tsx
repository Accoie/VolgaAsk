import { useRef, useEffect, useState } from 'react'
import { DocumentAction } from '../documents/DocumentList'
import { errorMessage } from '../shared/http/errors'
import { ComponentForm } from './ComponentForm'
import type { TemplateField, ProfileSource } from './templateTypes'
import type { useFieldLibrary } from './editor/useFieldLibrary'

type Library = ReturnType<typeof useFieldLibrary>
type PanelProps = {
  library: Library
  sources: ProfileSource[]
  usedComponentKeys: Set<string>
  insert?: (key: string) => void
}

export function FieldPanel(props: PanelProps) {
  const { library, sources } = props
  const { draft, edit, selectedField, saveField, remember } = library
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
            save={saveField}
            values={draft.formValues}
            remember={remember}
            cancel={() => edit()}
          />
        </>
      ) : (
        <ComponentLibrary {...props} />
      )}
    </section>
  )
}

function ComponentLibrary({ library, usedComponentKeys, insert }: PanelProps) {
  const { visible, local, pendingDeletion, deleting, edit, setPendingDeletion, removeField } = library
  return (
    <>
      {pendingDeletion && (
        <DeleteComponentDialog
          field={pendingDeletion}
          pending={deleting}
          remove={removeField}
          cancel={() => setPendingDeletion(undefined)}
        />
      )}
      {usedComponentKeys.size > 0 && <BoundFields keys={usedComponentKeys} library={library} />}
      <button onClick={() => edit({ scope: 'new' })}>＋ Добавить поле</button>
      <label className="component-search">
        Библиотека компонентов
        <input
          type="search"
          placeholder="По названию или ключу"
          value={library.draft.componentSearch}
          onChange={(event) => library.setSearch(event.target.value)}
        />
      </label>
      <div className="component-list">
        {!visible.length && <p>{local.size ? 'Компоненты не найдены.' : 'Компонентов пока нет.'}</p>}
        {visible.map((field) => (
          <ComponentRow
            key={field.key}
            field={field}
            insert={insert}
            bound={usedComponentKeys.has(field.key)}
            edit={() => edit({ scope: 'library', key: field.key })}
            remove={() => setPendingDeletion(field)}
          />
        ))}
      </div>
    </>
  )
}

type RowProps = { field: TemplateField; insert?: PanelProps['insert']; bound: boolean; edit: () => void; remove: () => void }

function ComponentRow({ field, insert, bound, edit, remove }: RowProps) {
  return (
    <div className="component-row">
      <button disabled={!insert} onMouseDown={(event) => event.preventDefault()} onClick={() => insert?.(field.key)}>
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
        onClick={edit}
      >
        ⚙
      </button>
      <div className="document-title-actions">
        <DocumentAction
          icon="delete"
          label={bound ? 'Сначала уберите компонент из шаблона' : 'Удалить «' + field.label + '»'}
          disabled={bound}
          onClick={remove}
        />
      </div>
    </div>
  )
}
function DeleteComponentDialog({
  field,
  pending,
  remove,
  cancel,
}: {
  field: TemplateField
  pending: boolean
  remove: (field: TemplateField) => Promise<void>
  cancel: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  async function confirm() {
    setError('')
    try {
      await remove(field)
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
        else cancel()
      }}
    >
      <h2 id="delete-component-title">Удалить компонент?</h2>
      <p>«{field.label}» исчезнет из библиотеки компонентов.</p>
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button type="button" disabled={pending} onClick={cancel}>
          Отмена
        </button>
        <button type="button" className="danger" disabled={pending} onClick={confirm}>
          {pending ? 'Удаляю…' : 'Удалить'}
        </button>
      </div>
    </dialog>
  )
}

function BoundFields({ keys: usedComponentKeys, library }: { keys: Set<string>; library: Library }) {
  const { local, edit } = library
  return (
    <div className="bound-fields">
      {Array.from(usedComponentKeys).map((key) => {
        const field = local.get(key)
        if (!field) return null
        return (
          <button key={key} onClick={() => edit({ scope: 'template', key })}>
            {field.label}
            {field.required && ' *'}
            <span aria-hidden="true">›</span>
          </button>
        )
      })}
    </div>
  )
}
