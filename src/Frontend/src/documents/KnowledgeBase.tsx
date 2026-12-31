import { ListSkeleton } from '../shared/Skeletons'
import { useInvalidateResources } from '../shared/queryClient'
import { searchDelayMs } from '../shared/useResource'
import { Pagination } from '../shared/Pagination'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import type {
  LibraryDocumentEntry,
  PortalDocumentEntry,
  DocumentTitle,
  KnowledgeCatalog,
  KnowledgeSection,
} from './knowledgeTypes'
import {
  buildCatalogPath,
  pageSize,
  fetchKnowledgeCatalog,
  refreshPortalCatalog,
  fetchAmendmentTargets,
  uploadDocument,
  importPortalDocument,
  updatePortalDocument,
  deleteDocument,
} from './knowledgeApi'
import { FilterTabs } from '../shared/FilterTabs'
import { usePolling } from '../shared/usePolling'
import { HttpError } from '../shared/http/errors'
import { useOperation } from '../shared/useOperation'
import { DocumentAction, DocumentRow } from './DocumentList'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import { DocumentPreview } from './DocumentPreview'
import { useSessionState } from '../shared/sessionState'

const EDITABLE_DOCUMENT_REQUIRED = 'Выберите хотя бы один изменяемый документ.'
const DOCUMENT_PROCESSING_FAILED = 'Не удалось обработать документ.'

const retryDelayMs = 5000
const catalogPollMs = 60_000
const states: Record<string, string> = {
  queued: 'В очереди',
  indexing: 'Обрабатывается',
  ready: 'В базе',
  deleting: 'Удаляется',
  failed: 'Не добавлен',
}
const errors: Record<string, string> = {
  index_cleared: 'Поисковый индекс очищен. Добавьте PDF повторно, чтобы вернуть его в поиск.',
  checker_timeout: 'Модель Волгатеха не успела проверить текст. Попробуйте загрузить PDF повторно.',
  checker_unavailable: 'Модель Волгатеха не смогла проверить текст. Повторите загрузку позже.',
  too_many_pages: 'Документ содержит более 2000 страниц. Разделите его на части.',
  unreadable_text:
    'Не удалось распознать связный текст. Попробуйте загрузить более чёткий скан или PDF с текстовым слоем.',
  ocr_failed: 'Не удалось обработать скан. Проверьте, что PDF открывается, и попробуйте загрузить его снова.',
  ocr_timeout: 'Распознавание заняло слишком много времени. Разделите PDF на части и загрузите их отдельно.',
  ocr_unavailable: 'Распознавание временно недоступно. Повторите загрузку позже.',
  invalid_pdf: 'Файл не является PDF.',
  conversion_failed: 'Не удалось прочитать PDF. Проверьте файл и защиту паролем.',
  portal_changed: 'На портале появилась другая версия. Дождитесь обновления каталога.',
  delete_failed: 'Не удалось удалить документ. Повторите удаление.',
  download_failed: 'Не удалось скачать документ с портала.',
  index_failed: 'Ошибка индексации. Попробуйте загрузить документ ещё раз.',
}

function hasPendingDocuments(page: KnowledgeCatalog) {
  return page.hasPending
}

function useKnowledgeBase(storageKey: string) {
  const [section, setSection] = useSessionState<KnowledgeSection>(storageKey + '.kb.tab', 'library')
  const [search, setSearch] = useSessionState(storageKey + '.kb.search', '')
  const [offset, setOffset] = useSessionState(storageKey + '.kb.offset', 0)
  const query = search.trim()
  const page = usePolling({
    group: 'knowledge',
    path: buildCatalogPath(section, query, offset),
    load: fetchKnowledgeCatalog,
    pending: hasPendingDocuments,
    intervalMs: retryDelayMs,
    idleIntervalMs: catalogPollMs,
    delayMs: query ? searchDelayMs : 0,
  })
  if (offset && page.value && !page.value.items.length) setOffset(0)

  function selectSection(next: KnowledgeSection) {
    setSection(next)
    setOffset(0)
  }
  function searchDocuments(value: string) {
    setOffset(0)
    setSearch(value)
  }
  return { section, selectSection, search, searchDocuments, offset, setOffset, page }
}

function useDocumentActions(onUploaded: () => void, reload: () => void) {
  const { busy, error, setError, execute } = useOperation()
  const [checkingPortal, setCheckingPortal] = useState(false)
  const [pendingDeletionId, setPendingDeletionId] = useState('')
  const dialog = useDocumentDialog(setError)

  function submitDocumentUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    if (dialog.amends && !form.has('targetIds')) {
      setError(EDITABLE_DOCUMENT_REQUIRED)
      return
    }
    const source = dialog.uploadSource
    if (!source) return
    void execute(async () => {
      if (source === 'upload') await uploadDocument(form)
      else await importPortalDocument(source.id, form)
      reload()
      dialog.uploadDialog.current?.close()
      onUploaded()
    })
  }
  function updateDocument({ id, catalogDocumentId, updateChecksum }: LibraryDocumentEntry) {
    if (!catalogDocumentId || !updateChecksum) return
    void execute(async () => {
      try {
        await updatePortalDocument(catalogDocumentId, id, updateChecksum)
      } catch (error) {
        if (error instanceof HttpError && error.status === 409) reload()
        throw error
      }
      reload()
    })
  }
  function checkPortal() {
    void execute(() => refreshCatalog(setCheckingPortal, reload))
  }
  function confirmDocumentDeletion(id: string) {
    void execute(async () => {
      await deleteDocument(id)
      reload()
      setPendingDeletionId('')
    })
  }
  return {
    busy, error, pendingDeletionId, setPendingDeletionId, dialog,
    checkingPortal, checkPortal, updateDocument, submitDocumentUpload, confirmDocumentDeletion,
  }
}
type DocumentActions = ReturnType<typeof useDocumentActions>

function LibraryDocument({ documentEntry, state }: { documentEntry: LibraryDocumentEntry; state: DocumentActions }) {
  const { pendingDeletionId } = state
  const { setPreview } = state.dialog
  const openPreview =
    documentEntry.status === 'ready'
      ? () => setPreview({ path: `kb/documents/${documentEntry.id}/file`, title: documentEntry.title })
      : undefined
  return (
    <DocumentRow
      key={'library:' + documentEntry.id}
      title={documentEntry.title}
      onOpen={openPreview}
      details={
        <>
          <DocumentDetails documentEntry={documentEntry} />
          {documentEntry.updateChecksum && (
            <small>
              <button
                className="import-pdf"
                onClick={() => setPreview({ path: `kb/catalog/${documentEntry.catalogDocumentId}/file`, title: documentEntry.title })}
              >
                Новая версия на портале
              </button>
            </small>
          )}
        </>
      }
      titleActions={<LibraryActions {...{ documentEntry, state, openPreview }} />}
      actions={
        pendingDeletionId === documentEntry.id && <ConfirmDocumentDeletion id={documentEntry.id} state={state} />
      }
    />
  )
}

function PortalDocument({ documentEntry, state }: { documentEntry: PortalDocumentEntry; state: DocumentActions }) {
  const { busy } = state
  const { setPreview, openUploadDialog } = state.dialog
  const openPreview = () => setPreview({ path: `kb/catalog/${documentEntry.id}/file`, title: documentEntry.title })
  return (
    <DocumentRow
      key={'portal:' + documentEntry.id}
      title={documentEntry.title}
      onOpen={openPreview}
      details={
        <>
          <small className="kb-filename" title={documentEntry.filename}>
            {documentEntry.filename}
          </small>
          <small>
            <span className="document-state">Портал</span>
          </small>
          {documentEntry.otherCopy && <small>В базе есть другая редакция этого документа.</small>}
        </>
      }
      titleActions={
        <>
          <DocumentAction icon="preview" label="Просмотреть документ" onClick={openPreview} />
          <button
            className="import-pdf"
            disabled={busy || !documentEntry.canImport}
            onClick={() => openUploadDialog(documentEntry)}
          >
            {documentEntry.canImport ? 'Добавить' : 'PDF не проверен'}
          </button>
        </>
      }
    />
  )
}

export function KnowledgeBase({ storageKey }: { storageKey: string }) {
  const browser = useKnowledgeBase(storageKey)
  const { section, page, selectSection } = browser
  const invalidate = useInvalidateResources()
  const actions = useDocumentActions(() => selectSection('library'), () => {
    invalidate('suggestions')
    page.reload()
  })
  const { preview, setPreview, uploadSource } = actions.dialog
  const tabs = buildDocumentTabs(page.value)
  function changeSection(next: KnowledgeSection) {
    actions.setPendingDeletionId('')
    selectSection(next)
  }
  return (
    <section className="kb">
      {preview && (
        <DocumentPreview
          key={preview.path}
          path={preview.path}
          title={preview.title}
          format="pdf"
          onClose={() => setPreview(undefined)}
        />
      )}
      <DocumentTools actions={actions} browser={browser} />
      <CatalogStatus loading={page.loading} sync={page.value?.sync} showError={section !== 'library'} />
      <FilterTabs label="Источник документов" items={tabs} selected={section} onChange={changeSection} />
      {actions.error && !uploadSource && <p role="alert">{actions.error}</p>}
      <DocumentUploadDialog state={actions} />
      <KnowledgeDocumentList browser={browser} actions={actions} />
    </section>
  )
}

function CatalogStatus({ loading, sync, showError }: {
  loading: boolean
  sync?: KnowledgeCatalog['sync']
  showError: boolean
}) {
  const checked = sync?.refreshed && new Date(sync.refreshed).toLocaleString('ru-RU', {
    dateStyle: 'short',
    timeStyle: 'short',
  })
  if (showError && sync?.error) {
    return (
      <details className="catalog-warning">
        <summary>Не все документы удалось проверить</summary>
        {checked && <small>Портал проверен {checked}</small>}
        <p>{sync.error}</p>
      </details>
    )
  }
  return (
    <small className="catalog-time" role="status">
      {loading && <span className="skeleton" aria-hidden="true" />}
      {checked && <>Портал проверен {checked}</>}
    </small>
  )
}

function buildDocumentTabs(page?: KnowledgeCatalog) {
  return [
    { key: 'library', label: 'В базе', count: page?.libraryCount },
    { key: 'portal', label: 'С портала', count: page?.portalCount },
    { key: 'all', label: 'Все', count: page && page.libraryCount + page.portalCount },
  ] as const
}

function KnowledgeDocumentList({
  browser,
  actions,
}: {
  browser: ReturnType<typeof useKnowledgeBase>
  actions: DocumentActions
}) {
  const { section, search, offset, setOffset, page } = browser
  if (page.error)
    return (
      <p role="alert">
        {page.error}
        <button onClick={page.reload}>Повторить</button>
      </p>
    )
  const catalog = page.value
  if (!catalog) return <ListSkeleton label="Загрузка документов" />
  const count = buildDocumentTabs(catalog).find((tab) => tab.key === section)?.count ?? 0
  return (
    <>
      {!catalog.items.length && <p className="document-empty">{getEmptySectionMessage(search.trim(), section)}</p>}
      <div className="knowledge-list">
        {catalog.items.map((documentEntry) => {
          if (documentEntry.fromPortal)
            return <PortalDocument key={'portal:' + documentEntry.id} documentEntry={documentEntry} state={actions} />
          return <LibraryDocument key={'library:' + documentEntry.id} documentEntry={documentEntry} state={actions} />
        })}
      </div>
      <Pagination
        label="Страницы документов"
        page={offset / pageSize + 1}
        pageCount={Math.ceil(count / pageSize)}
        onChange={(page) => setOffset((page - 1) * pageSize)}
      />
    </>
  )
}

function getEmptySectionMessage(query: string, section: KnowledgeSection) {
  if (query) return 'Документы не найдены.'
  if (section === 'portal') return 'Нет новых документов с портала.'
  return 'Документов пока нет.'
}

function AmendmentTargets() {
  const [targets, setTargets] = useState<DocumentTitle[]>([])
  const [loaded, setLoaded] = useState(false)
  const [offset, setOffset] = useState(0)
  const [hasNextPage, setHasNextPage] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    fetchAmendmentTargets(offset, signal)
      .then((page) => {
        if (signal.aborted) return
        setLoaded(true)
        setTargets((previous) => [...previous, ...page])
        setHasNextPage(page.length === pageSize)
      })
      .catch((error) => {
        if (!signal.aborted) setError(error.message)
      })
    return () => controller.abort()
  }, [offset])

  return (
    <fieldset>
      <legend>Изменяемые документы</legend>
      {loaded && !targets.length && <p>Пока нет проиндексированных документов.</p>}
      {targets.map((documentEntry) => (
        <label className="kb-choice" key={documentEntry.id}>
          <input name="targetIds" type="checkbox" value={documentEntry.id} />
          {documentEntry.title} · {documentEntry.filename}
        </label>
      ))}
      {error && <p role="alert">{error}</p>}
      {hasNextPage && (
        <button
          type="button"
          onClick={() => {
            setHasNextPage(false)
            setOffset(offset + pageSize)
          }}
        >
          Показать ещё
        </button>
      )}
    </fieldset>
  )
}

function useDocumentDialog(setError: (message: string) => void) {
  const [uploadSource, setUploadSource] = useState<PortalDocumentEntry | 'upload' | null>(null)
  const [amends, setAmends] = useState(false)
  const [preview, setPreview] = useState<{ path: string; title: string }>()
  const uploadDialog = useRef<HTMLDialogElement>(null)

  function openUploadDialog(source: PortalDocumentEntry | 'upload') {
    setUploadSource(source)
    setAmends(false)
    setError('')
    uploadDialog.current?.showModal()
  }
  function closeUploadDialog() {
    setError('')
    setUploadSource(null)
  }
  return { uploadSource, closeUploadDialog, amends, setAmends, preview, setPreview, uploadDialog, openUploadDialog }
}

function DocumentUploadDialog({ state }: { state: DocumentActions }) {
  const { busy, submitDocumentUpload, error } = state
  const { uploadDialog, closeUploadDialog, uploadSource, amends, setAmends } = state.dialog
  return (
    <dialog
      ref={uploadDialog}
      className="kb-upload"
      aria-labelledby="kb-upload-title"
      onClose={closeUploadDialog}
      onCancel={(event) => {
        if (busy) event.preventDefault()
      }}
    >
      {uploadSource && (
        <form onSubmit={submitDocumentUpload}>
          <h2 id="kb-upload-title">Добавление документа</h2>
          <UploadSourceFields uploadSource={uploadSource} />
          <label>
            Дата документа (вступления в силу)
            <input name="date" type="date" required={uploadSource === 'upload'} />
          </label>
          <label className="kb-choice">
            <input type="checkbox" checked={amends} onChange={(event) => setAmends(event.target.checked)} />
            Вносит изменения в существующий документ
          </label>
          {amends && <AmendmentTargets />}
          {error && <p role="alert">{error}</p>}
          <div className="actions">
            <button type="button" disabled={busy} onClick={() => uploadDialog.current?.close()}>
              Отмена
            </button>
            <button className="primary" disabled={busy}>
              Добавить
            </button>
          </div>
        </form>
      )}
    </dialog>
  )
}

function DocumentDetails({ documentEntry }: { documentEntry: LibraryDocumentEntry }) {
  return (
    <>
      <small className="kb-filename" title={documentEntry.filename}>
        {documentEntry.filename}
      </small>
      <small>
        {documentEntry.date || documentEntry.effectiveDate || 'Дата не указана'} ·{' '}
        <span className={'document-state state-' + documentEntry.status}>{states[documentEntry.status]}</span>
      </small>
      {documentEntry.errorCode && <p role="alert">{errors[documentEntry.errorCode] || DOCUMENT_PROCESSING_FAILED}</p>}
      {documentEntry.date && documentEntry.effectiveDate && documentEntry.date !== documentEntry.effectiveDate && (
        <small>Вступает в силу {documentEntry.effectiveDate}</small>
      )}
      {documentEntry.targetTitles?.length > 0 && <small>Изменяет: {documentEntry.targetTitles.join(', ')}</small>}
    </>
  )
}

function UploadSourceFields({ uploadSource }: { uploadSource: PortalDocumentEntry | 'upload' }) {
  return (
    <>
      {' '}
      {uploadSource === 'upload' ? (
        <>
          <label>
            Файл PDF до 48 МБ
            <input name="file" type="file" accept=".pdf,application/pdf" required />
          </label>
          <label>
            Название документа
            <input name="title" maxLength={500} required />
          </label>
        </>
      ) : (
        <>
          <strong>{uploadSource.title}</strong>
          <small className="kb-filename" title={uploadSource.filename}>
            {uploadSource.filename}
          </small>
        </>
      )}
    </>
  )
}

async function refreshCatalog(setChecking: (value: boolean) => void, reload: () => void) {
  setChecking(true)
  try {
    await refreshPortalCatalog()
    reload()
  } finally {
    setChecking(false)
  }
}

function ConfirmDocumentDeletion({ id, state }: { id: string; state: DocumentActions }) {
  return (
    <>
      <button disabled={state.busy} onClick={() => state.confirmDocumentDeletion(id)}>
        Подтвердить удаление
      </button>
      <button onClick={() => state.setPendingDeletionId('')}>Отмена</button>
    </>
  )
}

function LibraryActions({ documentEntry, state, openPreview }: {
  documentEntry: LibraryDocumentEntry
  state: DocumentActions
  openPreview?: () => void
}) {
  if (!['ready', 'failed'].includes(documentEntry.status)) return null
  const disabled = state.busy || state.pendingDeletionId === documentEntry.id
  return (
    <>
      {documentEntry.updateChecksum && (
        <button className="import-pdf" disabled={disabled} onClick={() => state.updateDocument(documentEntry)}>
          Обновить
        </button>
      )}
      {openPreview && <DocumentAction icon="preview" label="Просмотреть документ" onClick={openPreview} />}
      <DocumentAction icon="delete" label="Удалить" disabled={disabled}
        onClick={() => state.setPendingDeletionId(documentEntry.id)} />
    </>
  )
}

function DocumentTools({ actions, browser }: { actions: DocumentActions; browser: ReturnType<typeof useKnowledgeBase> }) {
  const { search, searchDocuments } = browser
  const { openUploadDialog } = actions.dialog
  return (
    <div className="document-tools">
      <div className="history-search">
        <Icon name="search" />
        <input
          type="search"
          aria-label="Поиск по документам"
          placeholder="Поиск по названию или файлу"
          value={search}
          onChange={(event) => {
            actions.setPendingDeletionId('')
            searchDocuments(event.target.value)
          }}
        />
      </div>
      <button
        type="button"
        className="check-portal"
        aria-label="Проверить портал"
        title="Проверить портал"
        aria-busy={actions.checkingPortal}
        disabled={actions.busy}
        onClick={actions.checkPortal}
      >
        <Icon name="refresh" />
      </button>
      <button className="primary" disabled={actions.busy} onClick={() => openUploadDialog('upload')}>
        <Icon name="plus" />
        Добавить PDF
      </button>
    </div>
  )
}
