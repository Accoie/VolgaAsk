import { useEffect, useState, type FormEvent } from 'react'
import { api, post, request } from './api'
import { DocumentPreview } from './DocumentPreview'
import { WordLayout, type WordEdit, type WordSelection } from './WordLayout'

type FieldType = 'string' | 'integer' | 'date' | 'boolean' | 'choice' | 'enum'
type Constraints = { min?: number; max?: number; pattern?: string }
type Component = { key: string; label: string; required: boolean; question?: string
  type: FieldType; constraints?: Constraints; options?: string[] }
type Block = { text: string; align?: string }
export type EditorData = { id: string; title: string; filename: string; revision: number; blocks: Block[]; components: Component[] }

const marker = (key: string) => '{{ ' + key + ' }}'
const types: Record<FieldType, string> = {
  string: 'Текст', integer: 'Целое число', date: 'Дата', boolean: 'Да или нет', choice: 'Выбор из списка', enum: 'Выбор из списка'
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

function ComponentForm({ initial, save, cancel }: {
  initial?: Component; save: (data: FieldOptions) => Promise<void>; cancel: () => void
}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [type, setType] = useState<FieldType>(initial?.type ?? 'string')
  const allowBounds = type === 'string' || type === 'integer'
  const allowOptions = type === 'choice' || type === 'enum' || type === 'string'
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    setBusy(true); setError('')
    try {
      const number = (name: string) => data.get(name) ? Number(data.get(name)) : undefined
      await save({ label: String(data.get('label')), required: data.has('required'), question: String(data.get('question') || ''),
        type, constraints: { min: number('min'), max: number('max'), pattern: String(data.get('pattern') || '') },
        options: String(data.get('options') || '').split('\n').map(option => option.trim()).filter(Boolean) })
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  return <form className="component-form" onSubmit={create}>
    <label>Название поля<input name="label" required maxLength={160} defaultValue={initial?.label} autoFocus /></label>
    <label>Вопрос заявителю (необязательно)<input name="question" maxLength={500} defaultValue={initial?.question || ''} /></label>
    <label className="check-field"><input type="checkbox" name="required" defaultChecked={initial?.required ?? true} />Обязательное поле</label>
    <label>Тип поля<select value={type} onChange={e => setType(e.target.value as FieldType)}>
      {(Object.keys(types) as FieldType[]).filter(value => value !== 'enum' || initial?.type === 'enum')
        .map(value => <option key={value} value={value}>{types[value]}</option>)}
    </select></label>
    {(allowBounds || allowOptions) && <fieldset><legend>Ограничения</legend>
      {allowBounds && <div className="field-bounds">
        <label>Минимум{type === 'string' && ' символов'}<input type="number" name="min" step="1" defaultValue={initial?.constraints?.min} /></label>
        <label>Максимум{type === 'string' && ' символов'}<input type="number" name="max" step="1" defaultValue={initial?.constraints?.max} /></label>
      </div>}
      {type === 'string' && <label>Формат (регулярное выражение)<input name="pattern" maxLength={300} defaultValue={initial?.constraints?.pattern} /></label>}
      {allowOptions && <label>Варианты, по одному на строку<textarea name="options" rows={3}
        required={type !== 'string'} defaultValue={initial?.options?.join('\n')} /></label>}
    </fieldset>}
    {error && <p role="alert">{error}</p>}
    <div className="actions"><button disabled={busy} className="primary">{initial ? 'Применить' : 'Создать'}</button>
      <button disabled={busy} type="button" onClick={cancel}>Отмена</button></div></form>
}

export function TemplateEditor({ initial, close }: { initial: EditorData; close: () => void }) {
  const [title, setTitle] = useState(initial.title)
  const [fields, setFields] = useState(initial.components)
  const [{ history, cursor }, setHistory] = useState({ history: [] as WordEdit[], cursor: 0 })
  const [layoutEdits, setLayoutEdits] = useState<WordEdit[]>([])
  const [selection, setSelection] = useState<WordSelection>()
  const [fieldForm, setFieldForm] = useState('')
  const [componentSearch, setComponentSearch] = useState('')
  const [configured, setConfigured] = useState<Record<string, Component>>({})
  const [layout, setLayout] = useState<{ file: Blob; blocks: string[] }>()
  const [preview, setPreview] = useState('')
  const [busy, setBusy] = useState(false)
  const [discard, setDiscard] = useState(false)
  const [error, setError] = useState('')
  const edits = history.slice(0, cursor)
  const blocks = paragraphs(initial.blocks, edits)
  const components = new Map(fields.map(field => [field.key, configured[field.key] ?? field]))
  const componentQuery = componentSearch.trim().toLocaleLowerCase()
  const visibleComponents = Array.from(components.values()).filter(field =>
    `${field.label} ${field.key} ${field.question || ''}`.toLocaleLowerCase().includes(componentQuery))
  const used = new Set(blocks.flatMap(block => Array.from(block.text.matchAll(/\{\{\s*([a-z][a-z0-9_]*)\s*\}\}/g), m => m[1])))
  const prefix = 'templates/' + initial.id
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])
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
  function changeText(edit: WordEdit) {
    setHistory(current => ({ history: [...current.history.slice(0, current.cursor), edit], cursor: current.cursor + 1 }))
    setError('')
  }
  function move(next: number) {
    setHistory({ history, cursor: next }); setSelection(undefined)
    setLayoutEdits(history.slice(0, next))
  }
  async function submit(action: 'preview' | 'publish') {
    setBusy(true); setError('')
    try {
      const body = post({ title, revision: initial.revision, edits, fields: Object.values(configured) })
      if (action === 'publish') { await api(prefix + '/publish', body); close() }
      else setPreview(URL.createObjectURL(await (await request(prefix + '/preview?format=pdf', body)).blob()))
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  async function saveField(options: FieldOptions) {
    if (fieldForm === 'new') {
      const field = await api<Component>('templates/components', post(options))
      setFields([...fields, field])
    } else {
      setConfigured({ ...configured, [fieldForm]: { ...components.get(fieldForm)!, ...options } })
    }
    setFieldForm('')
  }
  return <main className="template-editor">
    <div className="editor-heading"><button disabled={busy} onClick={() =>
      cursor || title !== initial.title || Object.keys(configured).length ? setDiscard(true) : close()}>← К шаблонам</button>
      <h1>Редактор шаблона</h1><div className="actions">
        <button disabled={busy || !title.trim()} onClick={() => submit('preview')}>Предпросмотр</button>
        <button className="primary" disabled={busy || !title.trim()} onClick={() => submit('publish')}>Сохранить</button>
      </div></div>
    {error && <p role="alert">{error}</p>}
    {discard && <div className="actions" role="alert">Выйти без сохранения?
      <button onClick={close}>Выйти</button><button onClick={() => setDiscard(false)}>Продолжить работу</button></div>}
    <label>Название шаблона<input value={title} maxLength={500} onChange={e => setTitle(e.target.value)} /></label>
    <div className="editor-layout"><section className="editor-document">
      <div className="editor-toolbar">
        <button disabled={!cursor} aria-label="Отменить правку" title="Отменить правку" onClick={() => move(cursor - 1)}>↶</button>
        <button disabled={cursor === history.length} aria-label="Повторить правку" title="Повторить правку" onClick={() => move(cursor + 1)}>↷</button>
        <button disabled={!selection} onClick={() => selection && apply({ ...selection, text: '', deleteParagraph: true })}>Удалить абзац</button>
        <a href={'/api/' + prefix + '/source'} download={initial.filename}>Скачать оригинал</a>
      </div>
      <WordLayout file={layout?.file} blocks={layout?.blocks ?? []} labels={new Map(Array.from(components, ([key, field]) => [key, field.label]))}
        select={setSelection} change={changeText} /></section>
      <section className="component-panel"><h2>Компоненты</h2>
        <p>Нажмите на текст, чтобы редактировать или вставить компонент. Выделите текст, чтобы заменить его компонентом.</p>
        {fieldForm ? <ComponentForm key={fieldForm} initial={components.get(fieldForm)} save={saveField}
          cancel={() => setFieldForm('')} /> : <button onClick={() => setFieldForm('new')}>＋ Создать компонент</button>}
        <label className="component-search">Поиск компонентов<input type="search" placeholder="По названию или ключу"
          value={componentSearch} onChange={event => setComponentSearch(event.target.value)} /></label>
        <div className="component-list">{visibleComponents.length ? visibleComponents.map(field => <div className="component-row" key={field.key}>
          <button disabled={!selection}
            onMouseDown={e => e.preventDefault()} onClick={() => selection && apply({ ...selection, text: '', component: field.key })}>
            <span>{field.label}<small>{field.required ? 'Обязательное' : 'Необязательное'}</small></span><b>＋</b>
          </button>{used.has(field.key) && <button className="configure-field" title="Настроить поле в этом шаблоне"
            aria-label={'Настроить поле «' + field.label + '»'} onClick={() => setFieldForm(field.key)}>⚙</button>}</div>)
          : <p>{components.size ? 'Компоненты не найдены.' : 'Компонентов пока нет.'}</p>}</div>
      </section></div>
    {preview && <DocumentPreview pdfUrl={preview} title={title} close={() => setPreview('')} />}
  </main>
}
