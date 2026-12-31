import { DetailSkeleton, ListSkeleton } from '../shared/Skeletons'
import { useState, useRef, useEffect, type Dispatch, type SetStateAction } from 'react'
import type {
  ApplicationEntry,
  PendingApplication,
  RecognitionResult,
  SavedApplicationDetails,
  ApplicationScreen,
  ArchiveFilter,
} from './recognitionTypes'
import { DocumentUpload } from './DocumentUpload'
import { ApplicationIcon as Icon } from './ApplicationIcon'
import { ApplicationReview, SavedApplication } from './ApplicationReview'
import { buildApplicationPath, clearApplicationArchive, deleteApplication } from './recognitionApi'
import { useRecognitionUpload, useDocumentDrop } from './useRecognitionUpload'
import { useApplicationArchive } from './useApplicationArchive'
import { FilterTabs } from '../shared/FilterTabs'
import { errorMessage } from '../shared/http/errors'
import { useResource } from '../shared/useResource'
import '../recognition.css'

type DocumentRecognitionProps = {
  pending: PendingApplication[]
  setPending: Dispatch<SetStateAction<PendingApplication[]>>
}
type ApplicationDeletion = ReturnType<typeof useApplicationDeletion>
type ApplicationNavigation = ReturnType<typeof useApplicationNavigation>

export default function DocumentRecognition({ pending, setPending }: DocumentRecognitionProps) {
  const { navigation, archive, deletion, upload, drop, filters, returnToApplicationList, handleApplicationSaved } =
    useApplicationWorkflow(setPending)
  const { screen, selectedId, openApplicationScreen } = navigation
  const active = pending.find((row) => row.id === selectedId)

  return (
    <main className="application-workspace" {...drop.handlers}>
      <div className="application-content">
        {screen !== 'list' && (
          <button className="back-to-list back-button" onClick={returnToApplicationList}>
            Все заявления
          </button>
        )}
        {screen === 'list' && (
          <ApplicationList
            {...filters}
            pending={pending}
            archive={archive}
            deletion={deletion}
            openApplicationScreen={openApplicationScreen}
            dragging={drop.dragging}
          />
        )}
        {screen === 'upload' && (
          <DocumentUpload
            file={upload.file}
            busy={upload.recognizing}
            dragging={drop.dragging}
            error={upload.uploadError}
            onSelectFile={upload.chooseDocument}
            onRecognize={(file) => void upload.recognizeDocument(file)}
          />
        )}
        {screen === 'review' && active && (
          <ApplicationReview
            key={active.id}
            application={active}
            onUpdateFields={(extracted) =>
              setPending((rows) => rows.map((row) => (row.id === active.id ? { ...row, extracted } : row)))
            }
            onSaved={handleApplicationSaved}
          />
        )}
        {screen === 'saved' && <SavedApplicationPage id={selectedId} />}
      </div>
      {deletion.deleteTarget && <DeleteApplicationsDialog deletion={deletion} loading={archive.loading} />}
    </main>
  )
}

function useApplicationNavigation() {
  const [page, setPage] = useState<{ screen: ApplicationScreen; selectedId: string }>({
    screen: 'list',
    selectedId: '',
  })
  function openApplicationScreen(screen: ApplicationScreen, selectedId = '') {
    setPage({ screen, selectedId })
  }
  return { ...page, openApplicationScreen }
}

function SavedApplicationPage({ id }: { id: string }) {
  const { value, error, reload } = useResource<SavedApplicationDetails>(buildApplicationPath(id), 'applications')
  if (error)
    return (
      <p role="alert">
        {error}
        <button onClick={reload}>Повторить</button>
      </p>
    )
  if (!value) return <DetailSkeleton />
  return <SavedApplication application={value} />
}

type ApplicationDeleteTarget = ApplicationEntry | 'history'
function useApplicationDeletion(setPending: DocumentRecognitionProps['setPending'], refresh: () => void) {
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState('')
  const [deleteTarget, setDeleteTarget] = useState<ApplicationDeleteTarget | null>(null)
  async function deleteApplications(target: ApplicationDeleteTarget) {
    if (deleting) return
    setDeleting(true)
    setError('')
    try {
      if (target === 'history') {
        await clearApplicationArchive()
        setPending([])
      } else {
        if (!target.pending) await deleteApplication(target.id)
        setPending((rows) => rows.filter((row) => row.id !== target.id))
      }
      refresh()
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setDeleting(false)
    }
  }
  return { deleting, deleteTarget, setDeleteTarget, deleteApplications, error, setError }
}

type ApplicationListProps = {
  pending: PendingApplication[]
  archive: ReturnType<typeof useApplicationArchive>
  deletion: ApplicationDeletion
  filter: ArchiveFilter
  setFilter: (value: ArchiveFilter) => void
  query: string
  setQuery: (value: string) => void
  openApplicationScreen: ApplicationNavigation['openApplicationScreen']
  dragging: boolean
}

function buildApplicationEntries({ pending, archive, filter, query }: ApplicationListProps) {
  const term = query.trim().toLocaleLowerCase('ru')
  const drafts = pending.map((row) => ({
    id: row.id,
    createdAt: row.createdAt,
    applicant: row.file.name,
    pending: true,
    title: row.templates.find((template) => template.id === row.extracted?.template_id)?.title || 'Шаблон не выбран',
  }))
  const matching = drafts.filter((row) =>
    [row.title, row.applicant, new Date(row.createdAt).toLocaleDateString('ru-RU')]
      .join(' ')
      .toLocaleLowerCase('ru')
      .includes(term)
  )
  const ids = new Set(pending.map((row) => row.id))
  const archivedApplications = archive.records
    .filter((row) => !ids.has(row.id))
    .map((row) => ({ ...row, pending: false }))
  const rows: ApplicationEntry[] = []
  if (filter !== 'saved') rows.push(...matching)
  if (filter !== 'pending') rows.push(...archivedApplications)
  return {
    visible: rows.sort((left, right) => Date.parse(right.createdAt) - Date.parse(left.createdAt)),
    draftCount: matching.length,
  }
}

function ApplicationList(props: ApplicationListProps) {
  const { openApplicationScreen, archive, deletion, query, setQuery, filter, setFilter, dragging } = props
  const { loading, error } = archive
  const { deleting } = deletion
  const { visible, draftCount } = buildApplicationEntries(props)
  const filters = buildArchiveFilters(props, draftCount)
  return (
    <>
      <UploadButtons dragging={dragging} disabled={deleting} onStartUpload={() => openApplicationScreen('upload')} />
      <ApplicationSearch query={query} setQuery={setQuery} />
      <FilterTabs label="Статус заявления" items={filters} selected={filter} onChange={setFilter} />
      {deletion.error && <p role="alert">{deletion.error}</p>}
      {error && (
        <p role="alert">
          {error}
          <button onClick={archive.refresh}>Повторить</button>
        </p>
      )}
      <div className="application-list">
        {visible.map((row) => (
          <ApplicationRow key={row.id} {...{ row, deletion, loading, openApplicationScreen }} />
        ))}
      </div>
      <ArchivePagination archive={archive} filter={filter} query={query} count={visible.length} />
      <ApplicationFooter {...props} />
    </>
  )
}

function UploadButtons({
  dragging,
  disabled,
  onStartUpload,
}: {
  dragging: boolean
  disabled: boolean
  onStartUpload: () => void
}) {
  return (
    <>
      <div className="application-list-heading">
        <h1>Обработка заявлений</h1>
        <button className="action-primary recognize-action" disabled={disabled} onClick={onStartUpload}>
          <span className="recognize-icon" aria-hidden="true" />
          Новое заявление
        </button>
      </div>
      <button
        className={'application-drop-hint' + (dragging ? ' dragging' : '')}
        disabled={disabled}
        onClick={onStartUpload}
      >
        <Icon name="folder" />
        <strong>Перетащите заявление или выберите файл</strong>
        <small>JPG, PNG, DOCX, PDF, TXT до 12 МБ · Можно вставить текст</small>
      </button>
    </>
  )
}
function ApplicationRow({
  row,
  deletion,
  loading,
  openApplicationScreen,
}: {
  row: ApplicationEntry
  deletion: ApplicationDeletion
  loading: boolean
  openApplicationScreen: ApplicationNavigation['openApplicationScreen']
}) {
  const { deleting, setDeleteTarget } = deletion
  return (
    <article className="application-entry" key={row.id}>
      <button
        className="application-row"
        disabled={deleting}
        onClick={() => {
          openApplicationScreen(row.pending ? 'review' : 'saved', row.id)
        }}
      >
        <span className="application-symbol">
          <Icon name="document" />
        </span>
        <span className="application-title">
          <strong>{row.title}</strong>
          {row.applicant}
        </span>
        <time dateTime={row.createdAt}>{new Date(row.createdAt).toLocaleDateString('ru-RU')}</time>
        <small className={row.pending ? 'needs-review' : 'is-checked'}>
          {row.pending ? 'На проверке' : 'Проверено'}
        </small>
      </button>
      <button
        className="delete-application"
        disabled={loading || deleting}
        aria-label={`Удалить заявление «${row.title}»`}
        title="Удалить заявление"
        onClick={() => setDeleteTarget(row)}
      >
        <Icon name="delete" />
      </button>
    </article>
  )
}

function DeleteApplicationsDialog({ deletion, loading }: { deletion: ApplicationDeletion; loading: boolean }) {
  const { setDeleteTarget, deleteTarget, deleting, deleteApplications } = deletion
  const deleteDialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    deleteDialog.current?.showModal()
  }, [])
  const clearingHistory = deleteTarget === 'history'
  return (
    <dialog
      className="delete-dialog"
      ref={deleteDialog}
      aria-labelledby="delete-application-title"
      aria-describedby="delete-application-description"
      onClose={(event) => {
        setDeleteTarget(null)
        if (event.currentTarget.returnValue === 'delete' && deleteTarget) void deleteApplications(deleteTarget)
      }}
    >
      <h2 id="delete-application-title">{clearingHistory ? 'Очистить историю заявлений?' : 'Удалить заявление?'}</h2>
      <p id="delete-application-description">
        {clearingHistory
          ? 'Из вашей истории будут удалены все заявления, включая черновики и исходные файлы.'
          : `«${deleteTarget?.title ?? ''}» и его исходник будут удалены.`}
      </p>
      <form method="dialog" className="actions">
        <button>Отмена</button>
        <button type="submit" value="delete" className="danger" disabled={loading || deleting}>
          {clearingHistory ? 'Подтвердить очистку' : 'Подтвердить удаление'}
        </button>
      </form>
    </dialog>
  )
}

function useApplicationWorkflow(setPending: DocumentRecognitionProps['setPending']) {
  const navigation = useApplicationNavigation()
  const { screen, selectedId, openApplicationScreen } = navigation
  const [filter, setFilter] = useState<ArchiveFilter>('all')
  const [query, setQuery] = useState('')
  const archive = useApplicationArchive(query.trim(), screen === 'list' && filter !== 'pending')
  const deletion = useApplicationDeletion(setPending, archive.refresh)
  function reviewDocument(file: File, result: RecognitionResult) {
    const entry = { ...result, file, id: crypto.randomUUID(), createdAt: new Date().toISOString() }
    setPending((rows) => [entry, ...rows])
    openApplicationScreen('review', entry.id)
  }
  const upload = useRecognitionUpload({
    deleting: deletion.deleting,
    reviewDocument,
    setScreen: openApplicationScreen,
    setError: deletion.setError,
  })
  const drop = useDocumentDrop(screen, upload.recognizing || deletion.deleting, upload.chooseDocument)
  function returnToApplicationList() {
    upload.resetUpload()
    deletion.setError('')
    openApplicationScreen('list')
  }
  function handleApplicationSaved() {
    archive.refresh()
    setPending((rows) => rows.filter((row) => row.id !== selectedId))
    setFilter('all')
    setQuery('')
    openApplicationScreen('saved', selectedId)
  }
  return {
    navigation,
    archive,
    deletion,
    upload,
    drop,
    filters: { filter, setFilter, query, setQuery },
    returnToApplicationList,
    handleApplicationSaved,
  }
}

function ApplicationSearch({ query, setQuery }: Pick<ApplicationListProps, 'query' | 'setQuery'>) {
  return (
    <label className="application-search">
      <Icon name="search" />
      <input
        type="search"
        aria-label="Поиск по заявлениям"
        placeholder="Поиск по заявителю, названию или дате"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
      />
    </label>
  )
}

function buildArchiveFilters({ archive, filter }: ApplicationListProps, draftCount: number) {
  const { total, error, loading } = archive
  const showTotal = filter !== 'pending' && !loading && !error
  return [
    { key: 'all', label: 'Все', count: showTotal ? total + draftCount : undefined },
    { key: 'pending', label: 'На проверке', count: draftCount },
    { key: 'saved', label: 'Проверены', count: showTotal ? total : undefined },
  ] as const
}

function ApplicationFooter({ pending, archive, deletion }: ApplicationListProps) {
  const { loading, total } = archive
  const { deleting, setDeleteTarget } = deletion
  return (
      <div className="application-footer">
        {!!(total + pending.length) && (
          <button
            className="clear-applications"
            disabled={loading || deleting}
            onClick={() => setDeleteTarget('history')}
          >
            Очистить историю
          </button>
        )}
        {!!pending.length && <small>Заявления со статусом «На проверке» доступны до обновления страницы.</small>}
      </div>
  )
}

function ArchivePagination({ archive, filter, query, count }:
  Pick<ApplicationListProps, 'archive' | 'filter' | 'query'> & { count: number }
) {
  if (archive.error) return null
  if (filter !== 'pending') {
    if (archive.loading) return <ListSkeleton label="Загрузка заявлений" count={count ? 1 : 3} />
    if (archive.hasNextPage) {
      return <button className="load-more" onClick={archive.loadMore}>Показать ещё</button>
    }
  }
  if (count) return null
  return <p>{query || filter !== 'all' ? 'Нет заявлений по выбранным условиям.' : 'У вас пока нет заявлений.'}</p>
}
