import { fieldMarker } from './fieldMarker'
import { ComponentForm } from './ComponentForm'
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { api, errorMessage, post, request, type FieldType } from '../shared/api'
import { DocumentPreview } from '../documents/DocumentPreview'
import { DocumentAction } from '../documents/DocumentList'
import { readSession, writeSession } from '../shared/sessionState'
import { WordLayout, type WordEdit, type WordSelection } from './WordLayout'

const DRAFT_COMPONENT_DELETED = 'Эта версия черновика содержит удалённый компонент.'

type Constraints = { min?: number; max?: number; pattern?: string }
export type ProfileSource = { key: string; label: string; type: FieldType }
export type TemplateField = { key: string; profile_key?: string | null; label: string; required: boolean; question?: string
  type: FieldType; constraints?: Constraints; options?: string[] }
type Block = { text: string; align?: string }
export type EditorData = { id: string; title: string; filename: string; revision: number; blocks: Block[]; components: TemplateField[]; profile_sources: ProfileSource[] }

const marker = (key: string) => '{{ ' + key + ' }}'
const fieldKeys = (blocks: Block[]) => new Set(blocks.flatMap(block =>
  Array.from(block.text.matchAll(fieldMarker), match => match[1])))
function paragraphs(initial: Block[], edits: WordEdit[]) {
  const blocks = initial.map(block => ({ ...block }))
  for (const edit of edits) {
    const block = blocks[edit.paragraph]
    const chars = Array.from(block.text)
    const value = edit.component ? marker(edit.component) : edit.text
    block.text = edit.deleteParagraph ? '' : chars.slice(0, edit.start).join('') + value + chars.slice(edit.end).join('')
  }
  return blocks
}

export type FieldOptions = Omit<TemplateField, 'key'>
export type FormValues = Record<string, string>
type EditorDraft = {
  title: string; history: WordEdit[]; cursor: number; configured: Record<string, TemplateField>
  componentSearch: string; fieldForm: string; formValues?: FormValues
}

type EditorProps = { initial: EditorData; storageKey: string; close: () => void }
type EditorState = ReturnType<typeof useEditor>

function useEditor({ initial, storageKey, close }: EditorProps) {
  const draftKey = `${storageKey}.draft.${initial.id}.${initial.revision}`
  const [saved] = useState(() => readSession<EditorDraft | null>(draftKey, null))
  const [title, setTitle] = useState(saved?.title ?? initial.title)
  const [{ history, cursor }, setHistory] = useState({ history: saved?.history ?? [], cursor: saved?.cursor ?? 0 })
  const [layoutEdits, setLayoutEdits] = useState(() => history.slice(0, cursor))
  const [selection, setSelection] = useState<WordSelection>()
  const library = useFieldLibrary(initial, saved)
  const { fieldForm, formValues, configured, componentSearch } = library
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const edits = useMemo(() => history.slice(0, cursor), [history, cursor])
  const used = useMemo(() => fieldKeys(paragraphs(initial.blocks, edits)), [initial.blocks, edits])
  const prefix = 'templates/' + initial.id
  useLayoutEffect(() => {
    writeSession<EditorDraft>(draftKey, { title, history, cursor, configured, componentSearch, fieldForm, formValues })
  }, [draftKey, title, history, cursor, configured, componentSearch, fieldForm, formValues])
  const layout = useWordLayout(initial, layoutEdits, setError)
  return { initial, draftKey, close, title, setTitle, history, cursor, setHistory, selection, setSelection,
    library, layout, busy, setBusy, error, setError, edits, used, prefix, setLayoutEdits }
}

function useFieldLibrary(initial: EditorData, saved: EditorDraft | null) {
  const [fields, setFields] = useState(initial.components)
  const [fieldForm, setFieldForm] = useState(() => {
    if (!saved?.fieldForm) return ''
    if (saved.fieldForm === 'new') return 'new'
    return initial.components.some(field => field.key === saved.fieldForm) ? saved.fieldForm : ''
  })
  const [formValues, setFormValues] = useState(fieldForm ? saved?.formValues : undefined)
  const [deletingField, setDeletingField] = useState(false)
  const [componentSearch, setComponentSearch] = useState(saved?.componentSearch ?? '')
  const [configured, setConfigured] = useState<Record<string, TemplateField>>(saved?.configured ?? {})
  const components = useMemo(() => new Map(fields.map(field => [field.key, configured[field.key] ?? field])), [fields, configured])
  const labels = useMemo(() => new Map(Array.from(components, ([key, field]) => [key, field.label])), [components])
  const componentQuery = componentSearch.trim().toLocaleLowerCase()
  const visibleComponents = useMemo(() => Array.from(components.values()).filter(field =>
    `${field.label} ${field.key} ${field.question || ''}`.toLocaleLowerCase().includes(componentQuery)), [components, componentQuery])
  function openFieldForm(key: string) {
    if (key !== fieldForm) setFormValues(undefined)
    setFieldForm(key)
  }
  return { setFields, fieldForm, openFieldForm, formValues, setFormValues, deletingField, setDeletingField,
    componentSearch, setComponentSearch, configured, setConfigured, components, visibleComponents, labels }
}

function useWordLayout(initial: EditorData, layoutEdits: WordEdit[], setError: (message: string) => void) {
  const [layout, setLayout] = useState<{ file: Blob; blocks: string[] }>()
  useEffect(() => {
    const controller = new AbortController()
    setLayout(undefined)
    const body = post({ title: initial.title, revision: initial.revision, edits: layoutEdits })
    request(`templates/${initial.id}/layout`, { ...body, signal: controller.signal })
      .then(response => response.blob())
      .then(file => {
        if (controller.signal.aborted) return
        setLayout({ file, blocks: paragraphs(initial.blocks, layoutEdits).map(block => block.text) })
      })
      .catch(e => { if (!controller.signal.aborted) setError(e.message) })
    return () => controller.abort()
  }, [layoutEdits, initial, setError])

  return layout
}

export default function TemplateEditor(props: EditorProps) {
  const state = useEditor(props)
  return <main className="template-editor">
    <EditorHeading state={state} />
    <div className="editor-layout">
      <EditorDocument state={state} />
      <FieldPanel state={state} />
    </div>
  </main>
}

function EditorHeading({ state }: { state: EditorState }) {
  const [preview, setPreview] = useState<Blob>()
  const { title, setTitle, prefix, initial, busy, setBusy, error, setError,
    edits, draftKey, close, cursor } = state
  const { configured, fieldForm, formValues } = state.library
  const [discard, setDiscard] = useState(false)
  const hasChanges = cursor > 0 || title !== initial.title || Object.keys(configured).length > 0 || !!formValues
  function closeDraft() {
    writeSession(draftKey, null)
    close()
  }
  async function submit(action: 'preview' | 'publish') {
    setBusy(true); setError('')
    try {
      const body = post({ title, revision: initial.revision, edits, fields: Object.values(configured) })
      if (action === 'publish') { await api(prefix + '/publish', body); closeDraft() }
      else setPreview(await (await request(prefix + '/preview', body)).blob())
    } catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false) }
  }
  return <>
    {preview && <DocumentPreview file={preview} title={title} close={() => setPreview(undefined)} />}
    <div className="editor-heading"><button className="back-button" disabled={busy} onClick={() =>
      hasChanges ? setDiscard(true) : closeDraft()}>К шаблонам</button>
      <h1>Редактор шаблона</h1><div className="actions">
        <button disabled={busy || !!fieldForm || !title.trim()} onClick={() => submit('preview')}>Предпросмотр</button>
        <button className="primary" disabled={busy || !!fieldForm || !title.trim()} onClick={() => submit('publish')}>Опубликовать</button>
      </div></div>
    {error && <p role="alert">{error}</p>}
    {discard && <div className="actions" role="alert">Выйти без сохранения?
      <button onClick={closeDraft}>Выйти</button><button onClick={() => setDiscard(false)}>Продолжить работу</button></div>}
    <label>Название шаблона<input value={title} maxLength={500} onChange={e => setTitle(e.target.value)} /></label>
  </>
}

function createEditorCommands(state: EditorState) {
  const { history, edits, setHistory, setLayoutEdits, setSelection, setError, initial } = state
  const { components } = state.library
  function apply(edit: WordEdit) {
    const next = [...edits, edit]
    setHistory({ history: next, cursor: next.length })
    setLayoutEdits(next)
    setSelection(undefined); setError('')
  }
  function changeText(edit: WordEdit) {
    setHistory(current => ({ history: [...current.history.slice(0, current.cursor), edit], cursor: current.cursor + 1 }))
    setError('')
  }
  function move(next: number) {
    const nextEdits = history.slice(0, next)
    if (Array.from(fieldKeys(paragraphs(initial.blocks, nextEdits))).some(key => !components.has(key))) {
      setError(DRAFT_COMPONENT_DELETED)
      return
    }
    setHistory({ history, cursor: next }); setSelection(undefined)
    setLayoutEdits(nextEdits)
  }
  return { apply, changeText, move }
}

function EditorDocument({ state }: { state: EditorState }) {
  const { cursor, history, selection, setSelection, prefix, initial, layout, busy } = state
  const { labels, fieldForm, deletingField, components, openFieldForm } = state.library
  const { apply, move, changeText } = createEditorCommands(state)
  return <section className="editor-document">
    <div className="editor-toolbar">
      <button disabled={!cursor} aria-label="Отменить правку" title="Отменить правку" onClick={() => move(cursor - 1)}>↶</button>
      <button disabled={cursor === history.length} aria-label="Повторить правку" title="Повторить правку" onClick={() => move(cursor + 1)}>↷</button>
      <button disabled={!selection} onClick={() => selection && apply({ ...selection, text: '', deleteParagraph: true })}>Удалить абзац</button>
      <a href={'/api/' + prefix + '/source'} download={initial.filename}>Скачать оригинал</a>
    </div>
    <WordLayout file={layout?.file} blocks={layout?.blocks ?? []} labels={labels}
      select={setSelection} change={changeText} activeField={fieldForm} configure={key => {
        if (busy || deletingField || fieldForm || !components.has(key)) return
        setSelection(undefined)
        openFieldForm(key)
      }} /></section>
}

function createFieldCommands(state: EditorState, clearDeletion: () => void) {
  const { used, setError } = state
  const { fieldForm, setFields, components, setConfigured, setDeletingField, openFieldForm } = state.library
  async function saveField(options: FieldOptions) {
    if (fieldForm === 'new') {
      const field = await api<TemplateField>('templates/components', post(options))
      setFields(current => [...current, field])
    } else if (used.has(fieldForm)) {
      const field = components.get(fieldForm)
      if (!field) throw new Error(DRAFT_COMPONENT_DELETED)
      setConfigured(current => ({ ...current, [fieldForm]: { ...field, ...options } }))
    } else {
      const field = await api<TemplateField>('templates/components/' + fieldForm, { ...post(options), method: 'PUT' })
      setFields(current => current.map(item => item.key === field.key ? field : item))
      forgetSettings(field.key)
    }
    openFieldForm('')
  }

  function forgetSettings(key: string) {
    setConfigured(current => {
      const next = { ...current }
      delete next[key]
      return next
    })
  }

  async function removeField(field: TemplateField) {
    setDeletingField(true)
    setError('')
    try {
      await api('templates/components/' + field.key, { method: 'DELETE' })
      setFields(current => current.filter(item => item.key !== field.key))
      forgetSettings(field.key)
      clearDeletion()
    } finally { setDeletingField(false) }
  }
  return { saveField, removeField }
}

function DeleteComponentDialog({ field, pending, remove, cancel }: {
  field: TemplateField; pending: boolean; remove: (field: TemplateField) => Promise<void>; cancel: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [error, setError] = useState('')
  useEffect(() => { dialog.current?.showModal() }, [])

  async function confirm() {
    setError('')
    try {
      await remove(field)
    } catch (failure) {
      setError(errorMessage(failure))
    }
  }

  return <dialog className="delete-dialog" ref={dialog} aria-labelledby="delete-component-title"
    onCancel={event => {
      if (pending) event.preventDefault()
      else cancel()
    }}>
    <h2 id="delete-component-title">Удалить компонент?</h2>
    <p>«{field.label}» исчезнет из библиотеки компонентов.</p>
    {error && <p role="alert">{error}</p>}
    <div className="actions">
      <button type="button" disabled={pending} onClick={cancel}>Отмена</button>
      <button type="button" className="danger" disabled={pending} onClick={confirm}>
        {pending ? 'Удаляю…' : 'Удалить'}
      </button>
    </div>
  </dialog>
}

function FieldPanel({ state }: { state: EditorState }) {
  const [deleteField, setDeleteField] = useState<TemplateField>()
  const { used, busy, initial, selection } = state
  const { deletingField, fieldForm, components, formValues, setFormValues, componentSearch,
    setComponentSearch, visibleComponents, openFieldForm } = state.library
  const { apply } = createEditorCommands(state)
  const closeDeletion = () => setDeleteField(undefined)
  const { saveField, removeField } = createFieldCommands(state, closeDeletion)
  return <section className="component-panel"><h2>Поля документа</h2>
    <p>Нажмите на поле в документе для настройки. Чтобы вставить поле, поставьте курсор или выделите текст и выберите компонент ниже.</p>
    {deleteField && <DeleteComponentDialog field={deleteField} pending={deletingField}
      remove={removeField} cancel={closeDeletion} />}
    {!fieldForm && used.size > 0 && <div className="bound-fields">
      {Array.from(used).map(key => {
        const field = components.get(key)
        return field && <button key={key} disabled={busy || deletingField} onClick={() => openFieldForm(key)}>
          {field.label}{field.required && ' *'}<span aria-hidden="true">›</span>
        </button>
      })}
    </div>}
    {fieldForm && fieldForm !== 'new' && <p>{used.has(fieldForm) ? 'Настройки для этого шаблона' : 'Настройки в библиотеке'}</p>}
    {fieldForm ? <ComponentForm key={fieldForm} sources={initial.profile_sources} initial={components.get(fieldForm)} save={saveField}
      values={formValues} remember={setFormValues} cancel={() => openFieldForm('')} />
      : <button onClick={() => openFieldForm('new')}>＋ Добавить поле</button>}
    {!fieldForm && <><label className="component-search">Библиотека компонентов<input type="search" placeholder="По названию или ключу"
      value={componentSearch} onChange={event => setComponentSearch(event.target.value)} /></label>
      <div className="component-list">{visibleComponents.length ? visibleComponents.map(field => <div className="component-row" key={field.key}>
        <button disabled={!selection || deletingField}
          onMouseDown={e => e.preventDefault()} onClick={() => selection && apply({ ...selection, text: '', component: field.key })}>
          <span>{field.label}<small>{field.required ? 'Обязательное' : 'Необязательное'}</small></span><b>＋</b>
        </button>
        <button className="configure-field" title="Настроить компонент" disabled={deletingField}
          aria-label={'Настроить поле «' + field.label + '»'} onClick={() => openFieldForm(field.key)}>⚙</button>
        <div className="document-title-actions"><DocumentAction icon="delete"
          label={used.has(field.key) ? 'Сначала уберите компонент из шаблона' : 'Удалить «' + field.label + '»'}
          disabled={used.has(field.key) || deletingField} onClick={() => {
            openFieldForm('')
            setDeleteField(field)
          }} /></div>
      </div>)
        : <p>{components.size ? 'Компоненты не найдены.' : 'Компонентов пока нет.'}</p>}</div></>}
  </section>
}
