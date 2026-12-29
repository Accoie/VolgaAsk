import { ListSkeleton, PreviewSkeleton } from '../shared/Skeletons'
import { FilterTabs } from '../shared/FilterTabs'
import {
  deleteTemplate,
  importTemplate,
  uploadTemplate,
  previewTemplate,
  templatesPath,
  portalPath,
} from './templateApi'
import { useResource } from '../shared/useResource'
import { useMemo, useEffect, useRef, useState, type FormEvent } from 'react'

import { useOperation } from '../shared/useOperation'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import { DocxViewer } from '../documents/DocxViewer'
import { DocumentPreview } from '../documents/DocumentPreview'
import type { TemplateSummary, PortalTemplate } from './templateTypes'
import { DocumentAction } from '../documents/DocumentList'
import { useSessionState } from '../shared/sessionState'

type TemplateListItem = { kind: 'library'; item: TemplateSummary } | { kind: 'catalog'; item: PortalTemplate }
const titleCollator = new Intl.Collator('ru', { sensitivity: 'base', numeric: true })

function useTemplateList<T>(path: string, enabled = true) {
  const { value, loading, error, reload } = useResource<T[]>(enabled ? path : null)
  return { items: value ?? [], loading, error, retry: reload }
}

type TemplateLibraryProps = { onEditTemplate: (id: string) => void; storageKey: string }
type TemplateView = 'library' | 'portal' | 'all'

function useTemplateLibrary({ onEditTemplate, storageKey }: TemplateLibraryProps) {
  const [view, setView] = useSessionState<TemplateView>(storageKey + '.templates.view', 'library')
  const [portalRequested, setPortalRequested] = useState(view !== 'library')
  const [search, setSearch] = useSessionState(storageKey + '.templates.search', '')
  const [selectedId, setSelectedId] = useSessionState(storageKey + '.templates.selected', '')
  const details = useRef<HTMLElement>(null)
  const [pendingDeletionId, setPendingDeletionId] = useState('')
  const library = useTemplateList<TemplateSummary>(templatesPath)
  const portal = useTemplateList<PortalTemplate>(portalPath, portalRequested)

  function selectView(next: typeof view) {
    setPendingDeletionId('')
    setView(next)
    if (next !== 'library') setPortalRequested(true)
  }

  function refreshLists() {
    library.retry()
    if (portalRequested) portal.retry()
  }

  const actions = useTemplateActions({
    onEditTemplate,
    setSelectedId,
    setSearch,
    setView,
    setPendingDeletionId,
    refreshLists,
  })
  function selectTemplate(id: string) {
    setSelectedId(id)
    setPendingDeletionId('')
    actions.setError('')
    scrollToDetails(details.current)
  }
  const list = useVisibleTemplates({ library, portal, view, portalRequested, search })
  const selected = list.items.find((entry) => entry.item.id === selectedId) ?? list.items[0]
  return {
    actions,
    selected,
    search: {
      value: search,
      change: (value: string) => {
        setPendingDeletionId('')
        setSearch(value)
      },
    },
    list: { ...list, view, selectView, selectTemplate },
    deletion: { pendingDeletionId, setPendingDeletionId },
    details,
  }
}

function scrollToDetails(panel: HTMLElement | null) {
  const viewport = panel?.closest('main')
  const narrow = window.matchMedia('(max-width: 760px)').matches
  if (!panel || !viewport || !narrow) return
  const gapPx = 12
  viewport.scrollTop += panel.getBoundingClientRect().top - viewport.getBoundingClientRect().top - gapPx
}

function filterTemplates(library: TemplateSummary[], portal: PortalTemplate[], view: TemplateView, query: string) {
  const matchesSearch = (item: TemplateSummary | PortalTemplate) =>
    (item.title + ' ' + item.filename).toLocaleLowerCase().includes(query)
  const libraryItems: TemplateListItem[] = library.filter(matchesSearch).map((item) => ({ kind: 'library', item }))
  const portalItems: TemplateListItem[] = portal
    .filter((item) => !item.template && matchesSearch(item))
    .map((item) => ({ kind: 'catalog', item }))
  const byView = { library: libraryItems, portal: portalItems, all: [...libraryItems, ...portalItems] }
  const items = byView[view].sort(
    (left, right) =>
      titleCollator.compare(left.item.title, right.item.title) ||
      titleCollator.compare(left.item.filename, right.item.filename) ||
      left.kind.localeCompare(right.kind)
  )
  const tabs = [
    { key: 'library', label: 'Библиотека', count: libraryItems.length },
    { key: 'portal', label: 'Бланки МФЦ', count: portalItems.length },
    { key: 'all', label: 'Все', count: libraryItems.length + portalItems.length },
  ] as const

  return { items, tabs }
}

type TemplateState = ReturnType<typeof useTemplateLibrary>

export function TemplateLibrary(props: TemplateLibraryProps) {
  const state = useTemplateLibrary(props)
  const { search, actions, selected } = state
  const { isProcessingTemplate, setError, uploadDialog, error } = actions
  return (
    <section className="template-library">
      <div className="document-tools">
        <div className="history-search">
          <Icon name="search" />
          <input
            type="search"
            aria-label="Поиск шаблонов"
            placeholder="Поиск по названию или файлу"
            value={search.value}
            onChange={(event) => search.change(event.target.value)}
          />
        </div>
        <button
          className="primary"
          disabled={isProcessingTemplate}
          onClick={() => {
            setError('')
            uploadDialog.current?.showModal()
          }}
        >
          <Icon name="plus" />
          Загрузить шаблон
        </button>
      </div>
      <TemplateUploadDialog actions={actions} />
      {error && !uploadDialog.current?.open && <p role="alert">{error}</p>}
      <div className="library-layout">
        <TemplateRows list={state.list} selected={selected} disabled={isProcessingTemplate} />
        {selected && <TemplateDetails state={state} selected={selected} />}
      </div>
    </section>
  )
}

function TemplateStatus({ entry }: { entry: TemplateListItem }) {
  const published = entry.kind === 'library' && entry.item.revision > 0
  const libraryStatus = published ? 'Доступен в чате' : 'Черновик'
  return (
    <small className={'template-status' + (published ? ' published' : '')}>
      {entry.kind === 'catalog' ? 'Бланк МФЦ' : libraryStatus}
    </small>
  )
}

function TemplateThumbnail({ template }: { template: TemplateSummary }) {
  const [file, setFile] = useState<Blob>()
  const [expanded, setExpanded] = useState(false)
  const [failed, setFailed] = useState(false)
  const { id, title, revision } = template

  useEffect(() => {
    const controller = new AbortController()
    previewTemplate(id, { title, revision, edits: [], fields: [] }, controller.signal)
      .then((blob) => {
        if (!controller.signal.aborted) setFile(blob)
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true)
      })
    return () => controller.abort()
  }, [id, title, revision])

  if (failed) return <p role="alert">Предпросмотр недоступен. Откройте редактор для проверки шаблона.</p>
  if (!file)
    return (
      <div className="template-thumbnail">
        <PreviewSkeleton />
      </div>
    )
  return (
    <>
      <div className="template-thumbnail">
        <DocxViewer file={file} title={title} thumbnail />
        <button aria-label="Предпросмотр" title="Открыть предпросмотр" onClick={() => setExpanded(true)}>
          <Icon name="expand" />
        </button>
      </div>
      {expanded && <DocumentPreview file={file} title={title} onClose={() => setExpanded(false)} />}
    </>
  )
}

type TemplateActions = {
  onEditTemplate: TemplateLibraryProps['onEditTemplate']
  setSelectedId: (id: string) => void
  setSearch: (term: string) => void
  setView: (view: TemplateView) => void
  setPendingDeletionId: (id: string) => void
  refreshLists: () => void
}

function useTemplateActions({
  onEditTemplate,
  setSelectedId,
  setSearch,
  setView,
  setPendingDeletionId,
  refreshLists,
}: TemplateActions) {
  const { busy: isProcessingTemplate, execute: executeTemplateAction, error, setError } = useOperation()
  const uploadDialog = useRef<HTMLDialogElement>(null)

  function openTemplateEditor(entry: TemplateListItem) {
    return executeTemplateAction(async () => onEditTemplate(await resolveTemplateId(entry, refreshLists)))
  }

  function submitTemplateUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const body = new FormData(form)
    const file = body.get('file')
    if (!(file instanceof File) || !file.name.toLowerCase().endsWith('.docx')) {
      setError('Выберите бланк в формате DOCX.')
      return
    }
    void executeTemplateAction(async () => {
      const uploaded = await uploadTemplate(body)
      uploadDialog.current?.close()
      setSelectedId(uploaded.id)
      form.reset()
      setSearch('')
      setView('library')
      refreshLists()
    })
  }

  function removeTemplate(id: string) {
    return executeTemplateAction(async () => {
      await deleteTemplate(id)
      setPendingDeletionId('')
      refreshLists()
    })
  }
  return {
    openTemplateEditor,
    submitTemplateUpload,
    removeTemplate,
    uploadDialog,
    error,
    setError,
    isProcessingTemplate,
  }
}

function TemplateRows({
  list,
  selected,
  disabled,
}: {
  list: TemplateState['list']
  selected?: TemplateListItem
  disabled: boolean
}) {
  const { view, filters, selectView, selectTemplate, items, visibleLists, loading, showEmpty, importedAll } = list
  return (
    <div>
      <FilterTabs label="Источник шаблонов" selected={view} onChange={selectView} disabled={disabled} items={filters} />
      {visibleLists.map(
        (source, index) =>
          source.error && (
            <p key={index} role="alert">
              {source.error} <button onClick={source.retry}>Повторить</button>
            </p>
          )
      )}
      {loading && <ListSkeleton label="Загрузка шаблонов" />}
      {showEmpty && <p>{importedAll ? 'Все бланки МФЦ уже добавлены.' : 'Документы не найдены.'}</p>}
      {items.map((entry) => (
        <button
          className="template-row"
          key={entry.item.id}
          aria-pressed={entry === selected}
          disabled={disabled}
          onClick={() => selectTemplate(entry.item.id)}
        >
          <span className="file-mark">
            <Icon name="doc" />
          </span>
          <span>
            {entry.item.title}
            <TemplateStatus entry={entry} />
          </span>
          <Icon name="next" />
        </button>
      ))}
    </div>
  )
}

function TemplateDetails({ state, selected }: { state: TemplateState; selected: TemplateListItem }) {
  const { details, actions, deletion } = state
  const { isProcessingTemplate, openTemplateEditor } = actions
  return (
    <section ref={details} className="template-details" aria-label="Выбранный шаблон">
      <TemplateStatus entry={selected} />
      {selected.kind === 'library' && (
        <TemplateThumbnail key={selected.item.id + ':' + selected.item.revision} template={selected.item} />
      )}
      <div>
        <h2>{selected.item.title}</h2>
        <small>{selected.item.filename}</small>
      </div>
      {selected.kind === 'catalog' ? (
        <>
          <a href={selected.item.url} target="_blank" rel="noreferrer">
            Открыть бланк МФЦ
          </a>
          <button className="primary" disabled={isProcessingTemplate} onClick={() => void openTemplateEditor(selected)}>
            <Icon name="plus" />
            Создать по бланку
          </button>
        </>
      ) : (
        <TemplateLibraryActions selected={selected} actions={actions} deletion={deletion} />
      )}
    </section>
  )
}

function TemplateUploadDialog({ actions }: { actions: TemplateState['actions'] }) {
  const { isProcessingTemplate, setError, uploadDialog, error, submitTemplateUpload } = actions
  return (
    <dialog
      ref={uploadDialog}
      className="template-upload"
      aria-label="Загрузить шаблон"
      onClose={() => setError('')}
      onCancel={(event) => {
        if (isProcessingTemplate) event.preventDefault()
      }}
    >
      <form onSubmit={submitTemplateUpload}>
        <h2>Загрузить черновик</h2>
        <label>
          Название шаблона
          <input name="title" maxLength={500} required />
        </label>
        <label>
          DOCX до 12 МБ
          <input name="file" type="file" accept=".docx" required />
        </label>
        {error && <p role="alert">{error}</p>}
        <div className="actions">
          <button className="primary" disabled={isProcessingTemplate}>
            {isProcessingTemplate ? 'Загрузка…' : 'Добавить в библиотеку'}
          </button>
          <button type="button" disabled={isProcessingTemplate} onClick={() => uploadDialog.current?.close()}>
            Отмена
          </button>
        </div>
      </form>
    </dialog>
  )
}

function TemplateLibraryActions({
  selected,
  actions,
  deletion,
}: Pick<TemplateState, 'actions' | 'deletion'> & { selected: Extract<TemplateListItem, { kind: 'library' }> }) {
  const { isProcessingTemplate, openTemplateEditor, removeTemplate } = actions
  const { pendingDeletionId, setPendingDeletionId } = deletion
  return (
    <>
      <div className="actions document-title-actions">
        <button className="primary" disabled={isProcessingTemplate} onClick={() => void openTemplateEditor(selected)}>
          <Icon name="edit" />
          Редактировать
        </button>
        <DocumentAction
          icon="delete"
          label="Удалить шаблон"
          disabled={isProcessingTemplate || pendingDeletionId === selected.item.id}
          onClick={() => setPendingDeletionId(selected.item.id)}
        />
      </div>
      {pendingDeletionId === selected.item.id && (
        <div className="actions">
          <button
            className="remove-template"
            disabled={isProcessingTemplate}
            onClick={() => void removeTemplate(selected.item.id)}
          >
            Подтвердить удаление
          </button>
          <button disabled={isProcessingTemplate} onClick={() => setPendingDeletionId('')}>
            Отмена
          </button>
        </div>
      )}
    </>
  )
}

type TemplateCatalogs = {
  library: ReturnType<typeof useTemplateList<TemplateSummary>>
  portal: ReturnType<typeof useTemplateList<PortalTemplate>>
  view: TemplateView
  portalRequested: boolean
  search: string
}
function useVisibleTemplates({ library, portal, view, portalRequested, search }: TemplateCatalogs) {
  const visibleLists = view === 'all' ? [library, portal] : [view === 'library' ? library : portal]
  const loading = visibleLists.some((list) => list.loading)
  const query = search.trim().toLocaleLowerCase()
  const { items, tabs } = useMemo(
    () => filterTemplates(library.items, portal.items, view, query),
    [library.items, portal.items, view, query]
  )
  const portalReady = portalRequested && !portal.loading && !portal.error
  const showCount = { library: !library.loading, portal: portalReady, all: portalReady && !library.loading }
  const filters = tabs.map((tab) => ({ ...tab, count: showCount[tab.key] ? tab.count : undefined }))
  const showEmpty = !loading && !items.length && visibleLists.every((list) => !list.error)
  const importedAll = view === 'portal' && !query && portal.items.length > 0
  return { items, filters, visibleLists, loading, showEmpty, importedAll }
}

async function resolveTemplateId(entry: TemplateListItem, refreshLists: () => void) {
  if (entry.kind === 'library') return entry.item.id
  const imported = await importTemplate(entry.item.id)
  refreshLists()
  return imported.id
}
