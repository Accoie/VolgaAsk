import { useEffect, useLayoutEffect, useState, type FormEvent } from 'react'
import { api, post, request, type FieldType } from './api'
import { DocumentPreview } from './DocumentPreview'
import { DocumentAction } from './DocumentList'
import { readSession, writeSession } from './sessionState'
import { WordLayout, type WordEdit, type WordSelection } from './WordLayout'

const DRAFT_COMPONENT_DELETED = 'Эта версия черновика содержит удалённый компонент.'

type Constraints = { min?: number; max?: number; pattern?: string }
type ProfileSource = { key: string; label: string; type: FieldType }
type Component = { key: string; profile_key?: string | null; label: string; required: boolean; question?: string
  type: FieldType; constraints?: Constraints; options?: string[] }
type Block = { text: string; align?: string }
export type EditorData = { id: string; title: string; filename: string; revision: number; blocks: Block[]; components: Component[]; profile_sources: ProfileSource[] }

const marker = (key: string) => '{{ ' + key + ' }}'
const fieldKeys = (blocks: Block[]) => new Set(blocks.flatMap(block =>
  Array.from(block.text.matchAll(/\{\{\s*([a-z][a-z0-9_]*)\s*\}\}/g), match => match[1])))
const types: Record<FieldType, string> = {
  string: 'Текст', integer: 'Целое число', date: 'Дата', choice: 'Выбор из списка'
}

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

type FieldOptions = Omit<Component, 'key'>
type FormValues = Record<string, string>
type EditorDraft = {
  title: string; history: WordEdit[]; cursor: number; configured: Record<string, Component>
  componentSearch: string; fieldForm: string; formValues?: FormValues
}

function ComponentForm({ initial, sources, values, remember, save, cancel }: {
  sources: ProfileSource[]
  values?: FormValues; remember: (values: FormValues) => void
  initial?: Component; save: (data: FieldOptions) => Promise<void>; cancel: () => void
}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [type, setType] = useState<FieldType>((values?.type as FieldType | undefined) ?? initial?.type ?? 'string')
  const sourceType = type === 'choice' ? 'string' : type
  const compatibleSources = sources.filter(source => source.type === sourceType)
  const allowBounds = type === 'string' || type === 'integer'
  const allowOptions = type === 'choice'
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    setBusy(true); setError('')
    try {
      const number = (name: string) => data.get(name) ? Number(data.get(name)) : undefined
      await save({ label: String(data.get('label')), required: data.has('required'), question: String(data.get('question') || ''),
        type, profile_key: String(data.get('profile_key') ?? ''), constraints: { min: number('min'), max: number('max'), pattern: String(data.get('pattern') || '') },
        options: String(data.get('options') || '').split('\n').map(option => option.trim()).filter(Boolean) })
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  return <form className="component-form" onSubmit={create}
    onChange={event => remember(Object.fromEntries(new FormData(event.currentTarget)) as FormValues)}>
    <label>Название поля<input name="label" required maxLength={160} defaultValue={values?.label ?? initial?.label} autoFocus /></label>
    <label>Вопрос заявителю (необязательно)<input name="question" maxLength={500} defaultValue={values?.question ?? initial?.question ?? ''} /></label>
    <label className="check-field"><input type="checkbox" name="required" defaultChecked={values ? 'required' in values : initial?.required ?? true} />Обязательное поле</label>
    <label>Тип поля<select name="type" value={type} onChange={e => setType(e.target.value as FieldType)}>
      {(Object.keys(types) as FieldType[]).map(value => <option key={value} value={value}>{types[value]}</option>)}
    </select></label>
    <label>Источник автозаполнения
      <select name="profile_key" defaultValue={values?.profile_key ?? initial?.profile_key ?? ''}>
        <option value="">Без автозаполнения</option>
        {compatibleSources.map(source => <option key={source.key} value={source.key}>{source.label}</option>)}
      </select>
    </label>
    {(allowBounds || allowOptions) && <fieldset><legend>Ограничения</legend>
      {allowBounds && <div className="field-bounds">
        <label>Минимум{type === 'string' && ' символов'}<input type="number" name="min" step="1" defaultValue={values?.min ?? initial?.constraints?.min} /></label>
        <label>Максимум{type === 'string' && ' символов'}<input type="number" name="max" step="1" defaultValue={values?.max ?? initial?.constraints?.max} /></label>
      </div>}
      {type === 'string' && <label>Формат (регулярное выражение)<input name="pattern" maxLength={300} defaultValue={values?.pattern ?? initial?.constraints?.pattern} /></label>}
      {allowOptions && <label>Варианты, по одному на строку<textarea name="options" rows={3}
        required defaultValue={values?.options ?? initial?.options?.join('\n')} /></label>}
    </fieldset>}
    {error && <p role="alert">{error}</p>}
    <div className="actions"><button disabled={busy} className="primary">{initial ? 'Применить' : 'Создать'}</button>
      <button disabled={busy} type="button" onClick={cancel}>Отмена</button></div></form>
}

export function TemplateEditor({ initial, storageKey, close }: { initial: EditorData; storageKey: string; close: () => void }) {
  const draftKey = `${storageKey}.draft.${initial.id}.${initial.revision}`
  const [saved] = useState(() => readSession<EditorDraft | null>(draftKey, null))
  const [title, setTitle] = useState(saved?.title ?? initial.title)
  const [fields, setFields] = useState(initial.components)
  const [{ history, cursor }, setHistory] = useState({ history: saved?.history ?? [], cursor: saved?.cursor ?? 0 })
  const [layoutEdits, setLayoutEdits] = useState(() => history.slice(0, cursor))
  const [selection, setSelection] = useState<WordSelection>()
  const [fieldForm, setFieldForm] = useState(() => saved?.fieldForm === 'new' ||
    initial.components.some(field => field.key === saved?.fieldForm) ? saved!.fieldForm : '')
  const [formValues, setFormValues] = useState(fieldForm ? saved?.formValues : undefined)
  const [deleteField, setDeleteField] = useState<Component>()
  const [deletingField, setDeletingField] = useState(false)
  const [componentSearch, setComponentSearch] = useState(saved?.componentSearch ?? '')
  const [configured, setConfigured] = useState<Record<string, Component>>(saved?.configured ?? {})
  const [layout, setLayout] = useState<{ file: Blob; blocks: string[] }>()
  const [preview, setPreview] = useState<Blob>()
  const [busy, setBusy] = useState(false)
  const [discard, setDiscard] = useState(false)
  const [error, setError] = useState('')
  const edits = history.slice(0, cursor)
  const blocks = paragraphs(initial.blocks, edits)
  const components = new Map(fields.map(field => [field.key, configured[field.key] ?? field]))
  const componentQuery = componentSearch.trim().toLocaleLowerCase()
  const visibleComponents = Array.from(components.values()).filter(field =>
    `${field.label} ${field.key} ${field.question || ''}`.toLocaleLowerCase().includes(componentQuery))
  const used = fieldKeys(blocks)
  const prefix = 'templates/' + initial.id
  useLayoutEffect(() => {
    writeSession<EditorDraft>(draftKey, { title, history, cursor, configured, componentSearch, fieldForm, formValues })
  }, [draftKey, title, history, cursor, configured, componentSearch, fieldForm, formValues])
  useEffect(() => {
    const controller = new AbortController()
    setLayout(undefined)
    const body = post({ title: initial.title, revision: initial.revision, edits: layoutEdits })
    request(prefix + '/layout', { ...body, signal: controller.signal })
      .then(response => response.blob())
      .then(file => setLayout({ file, blocks: paragraphs(initial.blocks, layoutEdits).map(block => block.text) }))
      .catch(e => { if (!controller.signal.aborted) setError(e.message) })
    return () => controller.abort()
  }, [layoutEdits, initial, prefix])

  function apply(edit: WordEdit) {
    const next = [...edits, edit]
    setHistory({ history: next, cursor: next.length })
    setLayoutEdits(next)
    setSelection(undefined); setError('')
  }
  function closeDraft() {
    writeSession(draftKey, null)
    close()
  }
  function openFieldForm(key: string) {
    if (key !== fieldForm) setFormValues(undefined)
    setFieldForm(key)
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
  async function submit(action: 'preview' | 'publish') {
    setBusy(true); setError('')
    try {
      const body = post({ title, revision: initial.revision, edits, fields: Object.values(configured) })
      if (action === 'publish') { await api(prefix + '/publish', body); closeDraft() }
      else setPreview(await (await request(prefix + '/preview', body)).blob())
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  async function saveField(options: FieldOptions) {
    if (fieldForm === 'new') {
      const field = await api<Component>('templates/components', post(options))
      setFields(current => [...current, field])
    } else if (used.has(fieldForm)) {
      setConfigured(current => ({ ...current, [fieldForm]: { ...components.get(fieldForm)!, ...options } }))
    } else {
      const field = await api<Component>('templates/components/' + fieldForm, { ...post(options), method: 'PUT' })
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

  async function removeField(field: Component) {
    setDeletingField(true)
    setError('')
    try {
      await api('templates/components/' + field.key, { method: 'DELETE' })
      setFields(current => current.filter(item => item.key !== field.key))
      forgetSettings(field.key)
      setDeleteField(undefined)
    } catch (e) {
      setError((e as Error).message)
    } finally { setDeletingField(false) }
  }
  return <main className="template-editor">
    <div className="editor-heading"><button className="back-button" disabled={busy} onClick={() =>
      cursor || title !== initial.title || Object.keys(configured).length || formValues ? setDiscard(true) : closeDraft()}>К шаблонам</button>
      <h1>Редактор шаблона</h1><div className="actions">
        <button disabled={busy || !!fieldForm || !title.trim()} onClick={() => submit('preview')}>Предпросмотр</button>
        <button className="primary" disabled={busy || !!fieldForm || !title.trim()} onClick={() => submit('publish')}>Опубликовать</button>
      </div></div>
    {error && <p role="alert">{error}</p>}
    {discard && <div className="actions" role="alert">Выйти без сохранения?
      <button onClick={closeDraft}>Выйти</button><button onClick={() => setDiscard(false)}>Продолжить работу</button></div>}
    <label>Название шаблона<input value={title} maxLength={500} onChange={e => setTitle(e.target.value)} /></label>
    <div className="editor-layout"><section className="editor-document">
      <div className="editor-toolbar">
        <button disabled={!cursor} aria-label="Отменить правку" title="Отменить правку" onClick={() => move(cursor - 1)}>↶</button>
        <button disabled={cursor === history.length} aria-label="Повторить правку" title="Повторить правку" onClick={() => move(cursor + 1)}>↷</button>
        <button disabled={!selection} onClick={() => selection && apply({ ...selection, text: '', deleteParagraph: true })}>Удалить абзац</button>
        <a href={'/api/' + prefix + '/source'} download={initial.filename}>Скачать оригинал</a>
      </div>
      <WordLayout file={layout?.file} blocks={layout?.blocks ?? []} labels={new Map(Array.from(components, ([key, field]) => [key, field.label]))}
        select={setSelection} change={changeText} activeField={fieldForm} configure={key => {
          if (busy || deletingField || fieldForm || !components.has(key)) return
          setSelection(undefined)
          openFieldForm(key)
        }} /></section>
      <section className="component-panel"><h2>Поля документа</h2>
        <p>Нажмите на поле в документе для настройки. Чтобы вставить поле, поставьте курсор или выделите текст и выберите компонент ниже.</p>
        {deleteField && <div role="group" aria-label="Подтверждение удаления компонента">
          <p>Удалить «{deleteField.label}» из библиотеки?</p>
          <div className="actions">
            <button type="button" disabled={deletingField || used.has(deleteField.key)}
              onClick={() => removeField(deleteField)}>Удалить</button>
            <button type="button" disabled={deletingField} onClick={() => setDeleteField(undefined)}>Отмена</button>
          </div>
        </div>}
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
      </section></div>
    {preview && <DocumentPreview file={preview} title={title} close={() => setPreview(undefined)} />}
  </main>
}
