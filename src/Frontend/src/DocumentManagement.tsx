import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api, post, request } from './api'
import { WorkspaceIcon as Icon } from './WorkspaceIcon'
import { DocxViewer } from './DocxViewer'
import { DocumentPreview } from './DocumentPreview'
import { KnowledgeBase } from './KnowledgeBase'
import { TemplateEditor, type EditorData } from './TemplateEditor'
import { DocumentAction, DocumentListSkeleton } from './DocumentList'
import { useSessionState } from './sessionState'
import './templates.css'

type Template = { id: string; title: string; filename: string; revision: number }
type Source = { id: string; title: string; filename: string; url: string; template?: string }
type TemplateListItem = { kind: 'library'; item: Template } | { kind: 'catalog'; item: Source }
const titleCollator = new Intl.Collator('ru', { sensitivity: 'base', numeric: true })

export function DocumentManagement({ storageKey }: { storageKey: string }) {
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
  return <main className="management document-workspace">
    <div className="management-heading">
      <h1>Управление документами</h1>
      <div className="management-tabs" role="group" aria-label="Раздел документов">
        <button aria-pressed={section === 'kb'} onClick={() => setSection('kb')}><Icon name="folder" />База знаний</button>
        <button aria-pressed={section === 'templates'} onClick={() => setSection('templates')}><Icon name="doc" />Шаблоны</button>
      </div>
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
  const [selectedId, setSelectedId] = useSessionState(storageKey + '.templates.selected', '')
  const uploadDialog = useRef<HTMLDialogElement>(null)
  const details = useRef<HTMLElement>(null)
  const [removing, setRemoving] = useState('')
  const [error, setError] = useState('')
  const library = useTemplateList<Template>('templates')
  const portal = useTemplateList<Source>('templates/catalog', portalRequested)
  const visibleLists = view === 'all' ? [library, portal] : [view === 'library' ? library : portal]
  const loading = visibleLists.some(list => list.loading)

  function selectView(next: typeof view) {
    setRemoving('')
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
      const uploaded = await api<{ id: string }>('templates/upload', { method: 'POST', body })
      uploadDialog.current?.close()
      setSelectedId(uploaded.id)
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
  const selected = items.find(entry => entry.item.id === selectedId) ?? items[0]
  const tabs = [
    { key: 'library', label: 'Библиотека', count: libraryItems.length },
    { key: 'portal', label: 'Бланки МФЦ', count: portalItems.length },
    { key: 'all', label: 'Все', count: libraryItems.length + portalItems.length },
  ] as const

  return <section className="template-library">
    <div className="document-tools">
      <div className="history-search">
        <Icon name="search" />
        <input type="search" aria-label="Поиск шаблонов" placeholder="Поиск по названию или файлу"
          value={search} onChange={event => { setRemoving(''); setSearch(event.target.value) }} />
      </div>
      <button className="primary" disabled={opening} onClick={() => {
        setError('')
        uploadDialog.current?.showModal()
      }}><Icon name="plus" />Загрузить шаблон</button>
    </div>
    <dialog ref={uploadDialog} className="template-upload" aria-label="Загрузить шаблон"
      onClose={() => setError('')} onCancel={event => { if (opening) event.preventDefault() }}>
      <form onSubmit={upload}>
        <h2>Загрузить черновик</h2>
        <label>Название шаблона<input name="title" maxLength={500} required /></label>
        <label>DOCX или PDF до 12 МБ<input name="file" type="file" accept=".docx,.pdf" required /></label>
        {error && <p role="alert">{error}</p>}
        <div className="actions">
          <button className="primary" disabled={opening}>{opening ? 'Загрузка…' : 'Добавить в библиотеку'}</button>
          <button type="button" disabled={opening} onClick={() => uploadDialog.current?.close()}>Отмена</button>
        </div>
      </form>
    </dialog>
    {error && !uploadDialog.current?.open && <p role="alert">{error}</p>}
    <div className="library-layout">
      <div>
        <div className="library-tabs">
          {tabs.map(tab => <button key={tab.key} disabled={opening} aria-pressed={tab.key === view}
            onClick={() => selectView(tab.key)}>{tab.label}
            {(tab.key === 'library' ? !library.loading : portalRequested && !portal.loading && !portal.error) &&
              <span>{tab.count}</span>}
          </button>)}
        </div>
        {view !== 'portal' && library.error && <p role="alert">{library.error} <button onClick={library.retry}>Повторить</button></p>}
        {view !== 'library' && portal.error && <p role="alert">{portal.error} <button onClick={portal.retry}>Повторить</button></p>}
        {loading && <DocumentListSkeleton />}
        {!loading && !items.length && visibleLists.every(list => !list.error) && <p>
          {view === 'portal' && !query && portal.items.length ? 'Все бланки МФЦ уже добавлены.' : 'Документы не найдены.'}
        </p>}
        {items.map(entry => <button className="template-row" key={entry.item.id}
          aria-pressed={entry === selected} disabled={opening} onClick={() => {
            setSelectedId(entry.item.id)
            setRemoving('')
            setError('')
            const panel = details.current
            const view = panel?.closest('main')
            if (panel && view && window.matchMedia('(max-width: 760px)').matches) {
              view.scrollTop += panel.getBoundingClientRect().top - view.getBoundingClientRect().top - 12
            }
          }}>
          <span className="file-mark"><Icon name="doc" /></span>
          <span>{entry.item.title}<TemplateStatus entry={entry} /></span>
          <Icon name="next" />
        </button>)}
      </div>
      {selected && <section ref={details} className="template-details" aria-label="Выбранный шаблон">
        <TemplateStatus entry={selected} />
        {selected.kind === 'library' && <TemplateThumbnail key={selected.item.id + ':' + selected.item.revision} template={selected.item} />}
        <div><h2>{selected.item.title}</h2><small>{selected.item.filename}</small></div>
        {selected.kind === 'catalog' ? <>
          <a href={selected.item.url} target="_blank" rel="noreferrer">Открыть бланк МФЦ</a>
          <button className="primary" disabled={opening} onClick={() => open('', selected.item)}>
            <Icon name="plus" />Создать по бланку
          </button>
        </> : <>
          <div className="actions document-title-actions">
            <button className="primary" disabled={opening} onClick={() => open(selected.item.id)}>
              <Icon name="edit" />Редактировать
            </button>
            <DocumentAction icon="delete" label="Удалить шаблон" disabled={opening || removing === selected.item.id}
              onClick={() => setRemoving(selected.item.id)} />
          </div>
          {removing === selected.item.id && <div className="actions">
            <button className="remove-template" disabled={opening} onClick={() => remove(selected.item.id)}>Подтвердить удаление</button>
            <button disabled={opening} onClick={() => setRemoving('')}>Отмена</button>
          </div>}
        </>}
      </section>}
    </div>
  </section>
}

function TemplateStatus({ entry }: { entry: TemplateListItem }) {
  const published = entry.kind === 'library' && entry.item.revision > 0
  return <small className={'template-status' + (published ? ' published' : '')}>
    {entry.kind === 'catalog' ? 'Бланк МФЦ' : published ? 'Доступен в чате' : 'Черновик'}
  </small>
}

function TemplateThumbnail({ template }: { template: Template }) {
  const [file, setFile] = useState<Blob>()
  const [expanded, setExpanded] = useState(false)
  const [failed, setFailed] = useState(false)
  const { id, title, revision } = template

  useEffect(() => {
    const controller = new AbortController()
    request(`templates/${id}/preview`, { ...post({ title, revision, edits: [], fields: [] }), signal: controller.signal })
      .then(response => response.blob())
      .then(blob => { if (!controller.signal.aborted) setFile(blob) })
      .catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => controller.abort()
  }, [id, title, revision])

  if (failed) return <p role="alert">Предпросмотр недоступен. Откройте редактор для проверки шаблона.</p>
  if (!file) return <div className="loading" role="status"><span className="spinner" />Готовлю предпросмотр…</div>
  return <>
    <div className="template-thumbnail">
      <DocxViewer file={file} title={title} thumbnail />
      <button aria-label="Предпросмотр" title="Открыть предпросмотр" onClick={() => setExpanded(true)}><Icon name="expand" /></button>
    </div>
    {expanded && <DocumentPreview file={file} title={title} close={() => setExpanded(false)} />}
  </>
}
