import { searchDelayMs } from '../shared/useResource'
import { Pagination } from '../shared/Pagination'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import type { Entry, Candidate, DocumentTitle, Catalog, KnowledgeSection } from './knowledgeTypes'
import {
  catalogPath,
  pageSize,
  fetchCatalog,
  fetchAmendmentTargets,
  uploadDocument,
  importDocument,
  deleteDocument,
} from './knowledgeApi'
import { FilterTabs } from '../shared/FilterTabs'
import { usePolling } from '../shared/usePolling'
import { useOperation } from '../shared/useOperation'
import { DocumentAction, DocumentListSkeleton, DocumentRow } from './DocumentList'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import { DocumentPreview } from './DocumentPreview'
import { useSessionState } from '../shared/sessionState'

const EDITABLE_DOCUMENT_REQUIRED = 'Выберите хотя бы один изменяемый документ.'
const DOCUMENT_PROCESSING_FAILED = 'Не удалось обработать документ.'

const retryDelayMs = 5000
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
  unreadable_text: 'Не удалось распознать связный текст. Попробуйте загрузить более чёткий скан или PDF с текстовым слоем.',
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

function hasPendingDocuments(page: Catalog) {
  return page.hasPending
}

function useKnowledgeBase(storageKey: string) {
  const [section, setSection] = useSessionState<KnowledgeSection>(storageKey + '.kb.tab', 'library')
  const [search, setSearch] = useSessionState(storageKey + '.kb.search', '')
  const [offset, setOffset] = useState(0)
  const query = search.trim()
  const page = usePolling({
    path: catalogPath(section, query, offset),
    load: fetchCatalog,
    pending: hasPendingDocuments,
    intervalMs: retryDelayMs,
    delayMs: query ? searchDelayMs : 0,
  })
  useEffect(() => {
    if (offset && page.value && !page.value.items.length) setOffset(0)
  }, [offset, page.value])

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
  const [pendingDeletionId, setPendingDeletionId] = useState('')
  const dialog = useDocumentDialog(setError)

  function upload(event: FormEvent<HTMLFormElement>) {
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
      else await importDocument(source.id, form)
      reload()
      dialog.uploadDialog.current?.close()
      onUploaded()
    })
  }
  function confirmDelete(id: string) {
    void execute(async () => {
      await deleteDocument(id)
      reload()
      setPendingDeletionId('')
    })
  }
  return { busy, error, pendingDeletionId, setPendingDeletionId, dialog, upload, confirmDelete }
}
type DocumentActions = ReturnType<typeof useDocumentActions>

function LibraryDocument({ doc, state }: { doc: Entry; state: DocumentActions }) {
  const { busy, pendingDeletionId, setPendingDeletionId, confirmDelete } = state
  const { setPreview } = state.dialog
  const openPreview =
    doc.status === 'ready' ? () => setPreview({ path: `kb/documents/${doc.id}/file`, title: doc.title }) : undefined
  return (
    <DocumentRow
      key={'library:' + doc.id}
      title={doc.title}
      onOpen={openPreview}
      details={<DocumentDetails doc={doc} />}
      titleActions={
        ['ready', 'failed'].includes(doc.status) && (
          <>
            {openPreview && <DocumentAction icon="preview" label="Просмотреть документ" onClick={openPreview} />}
            <DocumentAction
              icon="delete"
              label="Удалить"
              disabled={busy || pendingDeletionId === doc.id}
              onClick={() => setPendingDeletionId(doc.id)}
            />
          </>
        )
      }
      actions={
        pendingDeletionId === doc.id && (
          <>
            <button disabled={busy} onClick={() => confirmDelete(doc.id)}>
              Подтвердить удаление
            </button>
            <button onClick={() => setPendingDeletionId('')}>Отмена</button>
          </>
        )
      }
    />
  )
}

function PortalDocument({ doc, state }: { doc: Candidate; state: DocumentActions }) {
  const { busy } = state
  const { setPreview, openForm } = state.dialog
  const openPreview = () => setPreview({ path: `kb/catalog/${doc.id}/file`, title: doc.title })
  return (
    <DocumentRow
      key={'portal:' + doc.id}
      title={doc.title}
      onOpen={openPreview}
      details={
        <>
          <small className="kb-filename" title={doc.filename}>
            {doc.filename}
          </small>
          <small>
            <span className="document-state">Портал</span>
          </small>
          {doc.otherCopy && <small>В базе есть другая редакция этого документа.</small>}
        </>
      }
      titleActions={
        <>
          <DocumentAction icon="preview" label="Просмотреть документ" onClick={openPreview} />
          <button className="import-pdf" disabled={busy || !doc.canImport} onClick={() => openForm(doc)}>
            {doc.canImport ? 'Добавить' : 'PDF не проверен'}
          </button>
        </>
      }
    />
  )
}

export function KnowledgeBase({ storageKey }: { storageKey: string }) {
  const browser = useKnowledgeBase(storageKey)
  const { section, page, selectSection, search, searchDocuments } = browser
  const actions = useDocumentActions(() => selectSection('library'), page.reload)
  const { preview, setPreview, openForm, uploadSource } = actions.dialog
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
          close={() => setPreview(undefined)}
        />
      )}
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
        <button className="primary" disabled={actions.busy} onClick={() => openForm('upload')}>
          <Icon name="plus" />
          Добавить PDF
        </button>
      </div>
      <FilterTabs label="Источник документов" items={tabs} selected={section} onChange={changeSection} />
      {actions.error && !uploadSource && <p role="alert">{actions.error}</p>}
      <DocumentUploadDialog state={actions} />
      <KnowledgeDocumentList browser={browser} actions={actions} />
    </section>
  )
}

function buildDocumentTabs(page?: Catalog) {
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
  if (!catalog) return <DocumentListSkeleton />
  const count = buildDocumentTabs(catalog).find((tab) => tab.key === section)?.count ?? 0
  return (
    <>
      {section !== 'library' && catalog.sync?.error && <p role="status">{catalog.sync.error}</p>}
      {!catalog.items.length && <p className="document-empty">{emptyMessage(search.trim(), section)}</p>}
      <div className="knowledge-list">
        {catalog.items.map((doc) => {
          if (doc.fromPortal) return <PortalDocument key={'portal:' + doc.id} doc={doc} state={actions} />
          return <LibraryDocument key={'library:' + doc.id} doc={doc} state={actions} />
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

function emptyMessage(query: string, section: KnowledgeSection) {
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
      {targets.map((doc) => (
        <label className="kb-choice" key={doc.id}>
          <input name="targetIds" type="checkbox" value={doc.id} />
          {doc.title} · {doc.filename}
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
  const [uploadSource, setUploadSource] = useState<Candidate | 'upload' | null>(null)
  const [amends, setAmends] = useState(false)
  const [preview, setPreview] = useState<{ path: string; title: string }>()
  const uploadDialog = useRef<HTMLDialogElement>(null)

  function openForm(source: Candidate | 'upload') {
    setUploadSource(source)
    setAmends(false)
    setError('')
    uploadDialog.current?.showModal()
  }
  return { uploadSource, setUploadSource, amends, setAmends, preview, setPreview, uploadDialog, openForm }
}

function DocumentUploadDialog({ state }: { state: DocumentActions }) {
  const { busy, upload, error } = state
  const { uploadDialog, setUploadSource, uploadSource, amends, setAmends } = state.dialog
  return (
    <dialog
      ref={uploadDialog}
      className="kb-upload"
      aria-labelledby="kb-upload-title"
      onClose={() => setUploadSource(null)}
      onCancel={(event) => {
        if (busy) event.preventDefault()
      }}
    >
      {uploadSource && (
        <form onSubmit={upload}>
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

function DocumentDetails({ doc }: { doc: Entry }) {
  return (
    <>
      <small className="kb-filename" title={doc.filename}>
        {doc.filename}
      </small>
      <small>
        {doc.date || doc.effectiveDate || 'Дата не указана'} ·{' '}
        <span className={'document-state state-' + doc.status}>{states[doc.status]}</span>
      </small>
      {doc.errorCode && <p role="alert">{errors[doc.errorCode] || DOCUMENT_PROCESSING_FAILED}</p>}
      {doc.date && doc.effectiveDate && doc.date !== doc.effectiveDate && <small>Вступает в силу {doc.effectiveDate}</small>}
      {doc.targetTitles?.length > 0 && <small>Изменяет: {doc.targetTitles.join(', ')}</small>}
    </>
  )
}

function UploadSourceFields({ uploadSource }: { uploadSource: Candidate | 'upload' }) {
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
