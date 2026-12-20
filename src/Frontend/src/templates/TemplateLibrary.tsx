import { useResource } from '../shared/useResource'
import { useMemo, useEffect, useRef, useState, type FormEvent } from 'react'
import { api, errorMessage, post, request } from '../shared/api'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import { DocxViewer } from '../documents/DocxViewer'
import { DocumentPreview } from '../documents/DocumentPreview'
import type { EditorData } from './TemplateEditor'
import { DocumentAction, DocumentListSkeleton } from '../documents/DocumentList'
import { useSessionState } from '../shared/sessionState'

type Template = { id: string; title: string; filename: string; revision: number }
type Source = { id: string; title: string; filename: string; url: string; template?: string }
type TemplateListItem = { kind: 'library'; item: Template } | { kind: 'catalog'; item: Source }
const titleCollator = new Intl.Collator('ru', { sensitivity: 'base', numeric: true })

function useTemplateList<T>(path: string, enabled = true) {
  const { value, loading, error, reload } = useResource<T[]>(enabled ? path : null)
  return { items: value ?? [], loading, error, retry: reload }
}

type LibraryProps = { edit: (editor: EditorData) => void; storageKey: string }
type TemplateView = 'library' | 'portal' | 'all'

function useTemplateLibrary({ edit, storageKey }: LibraryProps) {
  const [view, setView] = useSessionState<TemplateView>(storageKey + '.templates.view', 'library')
  const [portalRequested, setPortalRequested] = useState(view !== 'library')
  const [search, setSearch] = useSessionState(storageKey + '.templates.search', '')
  const [selectedId, setSelectedId] = useSessionState(storageKey + '.templates.selected', '')
  const details = useRef<HTMLElement>(null)
  const [removing, setRemoving] = useState('')
  const library = useTemplateList<Template>('templates')
  const portal = useTemplateList<Source>('templates/catalog', portalRequested)
  const visibleLists = view === 'all' ? [library, portal] : [view === 'library' ? library : portal]
  const loading = visibleLists.some(list => list.loading)

  function selectView(next: typeof view) {
    setRemoving('')
    setView(next)
    if (next !== 'library') setPortalRequested(true)
  }

  function refreshLists() {
    library.retry()
    if (portalRequested) portal.retry()
  }

  const { open, upload, remove, uploadDialog, error, setError, opening } = useTemplateActions({ edit, setSelectedId, setSearch, setView, setRemoving, refreshLists })
  const query = search.trim().toLocaleLowerCase()
  const { items, tabs } = useMemo(() => filterTemplates(library.items, portal.items, view, query),
    [library.items, portal.items, view, query])
  const selected = items.find(entry => entry.item.id === selectedId) ?? items[0]
  return { view, portalRequested, search, setSearch, setSelectedId, details, removing, setRemoving,
    library, portal, visibleLists, loading, selectView, open, upload, remove, uploadDialog, error,
    setError, opening, query, items, selected, tabs }
}

function filterTemplates(library: Template[], portal: Source[], view: TemplateView, query: string) {
  const matchesSearch = (item: Template | Source) =>
    (item.title + ' ' + item.filename).toLocaleLowerCase().includes(query)
  const libraryItems: TemplateListItem[] = library.filter(matchesSearch)
    .map(item => ({ kind: 'library', item }))
  const portalItems: TemplateListItem[] = portal.filter(item => !item.template && matchesSearch(item))
    .map(item => ({ kind: 'catalog', item }))
  const byView = { library: libraryItems, portal: portalItems, all: [...libraryItems, ...portalItems] }
  const items = byView[view].sort((a, b) => titleCollator.compare(a.item.title, b.item.title) ||
    titleCollator.compare(a.item.filename, b.item.filename) || a.kind.localeCompare(b.kind))
  const tabs = [
    { key: 'library', label: 'Библиотека', count: libraryItems.length },
    { key: 'portal', label: 'Бланки МФЦ', count: portalItems.length },
    { key: 'all', label: 'Все', count: libraryItems.length + portalItems.length },
  ] as const

  return { items, tabs }
}

type TemplateState = ReturnType<typeof useTemplateLibrary>

export function TemplateLibrary(props: LibraryProps) {
  const state = useTemplateLibrary(props)
  const { setRemoving, search, setSearch, opening, setError, uploadDialog, error, upload, selected } = state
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
      <TemplateRows state={state} />
      {selected && <TemplateDetails state={state} selected={selected} />}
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

type TemplateActions = {
  edit: LibraryProps['edit']
  setSelectedId: (id: string) => void
  setSearch: (term: string) => void
  setView: (view: TemplateView) => void
  setRemoving: (id: string) => void
  refreshLists: () => void
}

function useTemplateActions({ edit, setSelectedId, setSearch, setView, setRemoving, refreshLists }: TemplateActions) {
  const [opening, setOpening] = useState(false)
  const uploadDialog = useRef<HTMLDialogElement>(null)
  const [error, setError] = useState('')
  async function change(action: () => Promise<void>) {
    if (opening) return
    setOpening(true); setError('')
    try { await action() }
    catch (e) { setError(errorMessage(e)) }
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
  return { open, upload, remove, uploadDialog, error, setError, opening }
}

function TemplateRows({ state }: { state: TemplateState }) {
  const { tabs, opening, view, selectView, library, portalRequested, portal, loading, items, visibleLists, query, selected, setSelectedId, setRemoving, setError, details } = state
  const portalReady = portalRequested && !portal.loading && !portal.error
  const showCount = { library: !library.loading, portal: portalReady, all: portalReady && !library.loading }
  return <div>
    <div className="library-tabs">
      {tabs.map(tab => <button key={tab.key} disabled={opening} aria-pressed={tab.key === view}
        onClick={() => selectView(tab.key)}>{tab.label}
        <span>{showCount[tab.key] && tab.count}</span>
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
}

function TemplateDetails({ state, selected }: { state: TemplateState; selected: TemplateListItem }) {
  const { details, opening, open, removing, setRemoving, remove } = state
  return <section ref={details} className="template-details" aria-label="Выбранный шаблон">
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
  </section>
}
