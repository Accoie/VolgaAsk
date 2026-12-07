import { useEffect, useState, type FormEvent } from 'react'
import { api, post } from './api'
import { KnowledgeBase } from './KnowledgeBase'
import { TemplateEditor, type EditorData } from './TemplateEditor'
import { DocumentAction, DocumentListSkeleton, DocumentRow } from './DocumentList'
import { useSessionState } from './sessionState'
import './templates.css'

type Template = { id: string; title: string; filename: string; revision: number }
type Source = { id: string; title: string; filename: string; url: string; template?: string }
type TemplateListItem = { kind: 'library'; item: Template } | { kind: 'catalog'; item: Source }
const titleCollator = new Intl.Collator('ru', { sensitivity: 'base', numeric: true })

export function DocumentManagement({ back, storageKey }: { back: () => void; storageKey: string }) {
  const [section, setSection] = useSessionState<'kb' | 'templates'>(storageKey + '.section', 'kb')
  const [editorId, setEditorId] = useSessionState(storageKey + '.editor', '')
  const [editor, setEditor] = useState<EditorData>()
  const [restoreError, setRestoreError] = useState('')
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    if (!editorId || editor) return
    const controller = new AbortController()
    api<EditorData>(`templates/${editorId}/editor`, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setEditor(data) })
      .catch(e => { if (!controller.signal.aborted) setRestoreError((e as Error).message) })
    return () => controller.abort()
  }, [editorId, editor, retry])
  function closeEditor() {
    setEditorId('')
    setEditor(undefined)
    setRestoreError('')
  }
  if (editor) return <TemplateEditor key={editor.id} initial={editor} storageKey={storageKey} close={closeEditor} />
  if (editorId) return <main className="management">
    {restoreError ? <><p role="alert">{restoreError}</p><button onClick={() => {
      setRestoreError(''); setRetry(value => value + 1)
    }}>Повторить</button></> : <p role="status">Загрузка редактора…</p>}
    <button className="back-button" onClick={closeEditor}>К шаблонам</button>
  </main>
  return <main className="management"><div className="management-title-row">
    <div className="management-title-block"><h1>Управление документами</h1></div>
    <div className="management-back-block"><button className="back-button" onClick={back}>К чату</button></div>
  </div>
    <div className="management-tabs">
      <button aria-pressed={section !== 'templates'} onClick={() => setSection('kb')}>База знаний</button>
      <button aria-pressed={section === 'templates'} onClick={() => setSection('templates')}>Шаблоны документов</button>
    </div>
    {section !== 'templates' && <KnowledgeBase storageKey={storageKey} />}
    {section === 'templates' && <TemplateLibrary storageKey={storageKey} edit={data => {
      setEditor(data)
      setEditorId(data.id)
    }} />}
  </main>
}

function useTemplateList<T>(path: string, enabled = true) {
  const [items, setItems] = useState<T[]>()
  const [error, setError] = useState('')
  const [refresh, setRefresh] = useState(0)
  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    api<T[]>(path, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setItems(data) })
      .catch(e => { if (!controller.signal.aborted) setError((e as Error).message) })
    return () => controller.abort()
  }, [path, enabled, refresh])
  return {
    items: items ?? [],
    loading: items === undefined && !error,
    error,
    retry: () => { setError(''); setRefresh(value => value + 1) },
  }
}

function TemplateLibrary({ edit, storageKey }: { edit: (data: EditorData) => void; storageKey: string }) {
  const [view, setView] = useSessionState<'library' | 'portal' | 'all'>(storageKey + '.templates.view', 'library')
  const [portalRequested, setPortalRequested] = useState(view !== 'library')
  const [search, setSearch] = useSessionState(storageKey + '.templates.search', '')
  const [opening, setOpening] = useState(false)
  const [removing, setRemoving] = useState('')
  const [error, setError] = useState('')
  const library = useTemplateList<Template>('templates')
  const portal = useTemplateList<Source>('templates/catalog', portalRequested)
  const visibleLists = view === 'all' ? [library, portal] : [view === 'library' ? library : portal]
  const loading = visibleLists.some(list => list.loading)

  function selectView(next: typeof view) {
    setView(next)
    if (next !== 'library') setPortalRequested(true)
  }

  async function change(action: () => Promise<void>) {
    if (opening) return
    setOpening(true); setError('')
    try { await action() }
    catch (e) { setError((e as Error).message) }
    finally { setOpening(false) }
  }

  function open(id: string, source?: Source) {
    return change(async () => {
      if (source && !source.template) {
        id = (await api<{ id: string }>(`templates/catalog/${source.id}/import`, post())).id
        refreshLists()
      }
      edit(await api<EditorData>(`templates/${id}/editor`))
    })
  }

  function refreshLists() {
    library.retry()
    if (portalRequested) portal.retry()
  }

  function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const body = new FormData(form)
    void change(async () => {
      await api('templates/upload', { method: 'POST', body })
      form.reset()
      setSearch('')
      setView('library')
      refreshLists()
    })
  }

  function remove(id: string) {
    return change(async () => {
      await api(`templates/${id}`, { method: 'DELETE' })
      setRemoving('')
      refreshLists()
    })
  }

  const query = search.trim().toLocaleLowerCase()
  const matchesSearch = (item: Template | Source) =>
    (item.title + ' ' + item.filename).toLocaleLowerCase().includes(query)
  const libraryItems: TemplateListItem[] = library.items.filter(matchesSearch)
    .map(item => ({ kind: 'library', item }))
  const portalItems: TemplateListItem[] = portal.items.filter(item => !item.template && matchesSearch(item))
    .map(item => ({ kind: 'catalog', item }))
  const items = (view === 'library' ? libraryItems : view === 'portal' ? portalItems : [...libraryItems, ...portalItems])
    .sort((a, b) => titleCollator.compare(a.item.title, b.item.title) ||
      titleCollator.compare(a.item.filename, b.item.filename) || a.kind.localeCompare(b.kind))
  const rows = items.map(entry => entry.kind === 'library'
    ? <DocumentRow key={'library:' + entry.item.id} title={entry.item.title} disabled={opening}
      onOpen={() => void open(entry.item.id)}
      details={<small>{entry.item.filename} · {entry.item.revision
        ? <span className="document-list-status">Доступен в чате</span> : 'Черновик'}</small>}
      titleActions={<>
        <DocumentAction icon="edit" label="Открыть редактор" disabled={opening} onClick={() => open(entry.item.id)} />
        <DocumentAction icon="delete" label="Удалить" disabled={opening || removing === entry.item.id}
          onClick={() => setRemoving(entry.item.id)} />
      </>}
      actions={removing === entry.item.id && <>
        <button disabled={opening} onClick={() => remove(entry.item.id)}>Подтвердить удаление</button>
        <button disabled={opening} onClick={() => setRemoving('')}>Отмена</button>
      </>} />
    : <DocumentRow key={'catalog:' + entry.item.id} title={entry.item.title} href={entry.item.url}
      details={<small>{entry.item.filename}</small>}
      titleActions={<>
        <DocumentAction icon="download" label="Скачать бланк" href={entry.item.url} />
        <DocumentAction icon="edit" label="Составить шаблон" disabled={opening} onClick={() => open('', entry.item)} />
      </>} />)
  return <section className="kb">
    <div className="actions">
      <button disabled={opening} aria-pressed={view === 'library'} onClick={() => selectView('library')}>В библиотеке</button>
      <button disabled={opening} aria-pressed={view === 'portal'} onClick={() => selectView('portal')}>Бланки МФЦ</button>
      <button disabled={opening} aria-pressed={view === 'all'} onClick={() => selectView('all')}>Все</button>
    </div>
    <input className="kb-search" type="search" aria-label="Поиск шаблонов" placeholder="Поиск по названию или имени файла"
      value={search} onChange={e => setSearch(e.target.value)} />
    {error && <p role="alert">{error}</p>}
    {view !== 'portal' && <details><summary>Загрузить свой шаблон</summary>
      <form onSubmit={upload}>
        <label>Название шаблона<input name="title" maxLength={500} required /></label>
        <label>Файл DOCX или PDF до 12 МБ<input name="file" type="file" accept=".docx,.pdf" required /></label>
        <button className="primary" disabled={opening}>Загрузить черновик</button>
      </form>
    </details>}
    {view !== 'portal' && library.error && <p role="alert">Библиотека: {library.error} <button onClick={library.retry}>Повторить</button></p>}
    {view !== 'library' && portal.error && <p role="alert">Бланки МФЦ: {portal.error} <button onClick={portal.retry}>Повторить</button></p>}
    {rows}
    {loading && <DocumentListSkeleton />}
    {!loading && !items.length && visibleLists.every(list => !list.error) && <p>
      {view === 'portal' && !query && portal.items.length ? 'Все бланки МФЦ уже добавлены.' : 'Документы не найдены.'}
    </p>}
  </section>
}
