import { useState, useRef, useEffect, type Dispatch, type SetStateAction } from 'react'
import type {
  ApplicationEntry,
  PendingApplication,
  Recognition,
  SavedDetails,
  Screen,
  ArchiveFilter,
} from './recognitionTypes'
import { DocumentUpload } from './DocumentUpload'
import { ApplicationIcon as Icon } from './ApplicationIcon'
import { ApplicationReview, SavedApplication } from './ApplicationReview'
import { applicationPath, clearArchive, deleteApplication } from './recognitionApi'
import { useRecognitionUpload, useDocumentDrop } from './useRecognitionUpload'
import { useApplicationArchive } from './useApplicationArchive'
import { FilterTabs } from '../shared/FilterTabs'
import { errorMessage } from '../shared/http/errors'
import { useResource } from '../shared/useResource'
import '../recognition.css'

type RecognitionProps = { pending: PendingApplication[]; setPending: Dispatch<SetStateAction<PendingApplication[]>> }
type Deletion = ReturnType<typeof useApplicationDeletion>
type Navigation = ReturnType<typeof useApplicationNavigation>

export default function DocumentRecognition({ pending, setPending }: RecognitionProps) {
  const { navigation, archive, deletion, upload, drop, filters, back, saved } = useApplicationWorkflow(setPending)
  const { screen, selectedId, open } = navigation
  const active = pending.find((row) => row.id === selectedId)

  return (
    <main className="application-workspace" {...drop.handlers}>
      <div className="application-content">
        {screen !== 'list' && (
          <button className="back-to-list back-button" onClick={back}>
            Все заявления
          </button>
        )}
        {screen === 'list' && (
          <ApplicationList
            {...filters}
            pending={pending}
            archive={archive}
            deletion={deletion}
            open={open}
            dragging={drop.dragging}
          />
        )}
        {screen === 'upload' && (
          <DocumentUpload
            file={upload.file}
            busy={upload.recognizing}
            dragging={drop.dragging}
            error={upload.uploadError}
            choose={upload.chooseDocument}
            recognize={upload.recognizeDocument}
          />
        )}
        {screen === 'review' && active && (
          <ApplicationReview
            key={active.id}
            application={active}
            update={(extracted) =>
              setPending((rows) => rows.map((row) => (row.id === active.id ? { ...row, extracted } : row)))
            }
            onSaved={saved}
          />
        )}
        {screen === 'saved' && <SavedDetailsPage id={selectedId} />}
      </div>
      <DeleteApplicationsDialog deletion={deletion} loading={archive.loading} />
    </main>
  )
}

function useApplicationNavigation() {
  const [page, setPage] = useState<{ screen: Screen; selectedId: string }>({ screen: 'list', selectedId: '' })
  function open(screen: Screen, selectedId = '') {
    setPage({ screen, selectedId })
  }
  return { ...page, open }
}

function SavedDetailsPage({ id }: { id: string }) {
  const { value, error, reload } = useResource<SavedDetails>(applicationPath(id))
  if (error)
    return (
      <p role="alert">
        {error}
        <button onClick={reload}>Повторить</button>
      </p>
    )
  if (!value) return <p role="status">Загружаем заявление…</p>
  return <SavedApplication application={value} />
}

type DeleteTarget = ApplicationEntry | 'history'
function useApplicationDeletion(setPending: RecognitionProps['setPending'], refresh: () => void) {
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState('')
  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget | null>(null)
  const deleteDialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (deleteTarget) deleteDialog.current?.showModal()
  }, [deleteTarget])
  async function deleteApplications(target: DeleteTarget) {
    if (deleting) return
    setDeleting(true)
    setError('')
    try {
      if (target === 'history') {
        await clearArchive()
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
  return { deleting, deleteTarget, setDeleteTarget, deleteDialog, deleteApplications, error, setError }
}

type ListProps = {
  pending: PendingApplication[]
  archive: ReturnType<typeof useApplicationArchive>
  deletion: Deletion
  filter: ArchiveFilter
  setFilter: (value: ArchiveFilter) => void
  query: string
  setQuery: (value: string) => void
  open: Navigation['open']
  dragging: boolean
}

function buildEntries({ pending, archive, filter, query }: ListProps) {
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
  const saved = archive.records.filter((row) => !ids.has(row.id)).map((row) => ({ ...row, pending: false }))
  const rows: ApplicationEntry[] = []
  if (filter !== 'saved') rows.push(...matching)
  if (filter !== 'pending') rows.push(...saved)
  return { visible: rows.sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt)), draftCount: matching.length }
}

function ApplicationList(props: ListProps) {
  const { open, archive, deletion, query, setQuery, filter, setFilter, dragging, pending } = props
  const { loading, error, total, hasNextPage, loadMore } = archive
  const { deleting, setDeleteTarget } = deletion
  const { visible, draftCount } = buildEntries(props)
  const showTotal = filter !== 'pending' && !loading && !error
  const filters = [
    { key: 'all', label: 'Все', count: showTotal ? total + draftCount : undefined },
    { key: 'pending', label: 'На проверке', count: draftCount },
    { key: 'saved', label: 'Проверены', count: showTotal ? total : undefined },
  ] as const
  return (
    <>
      <UploadButtons dragging={dragging} disabled={deleting} start={() => open('upload')} />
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
          <ApplicationRow key={row.id} {...{ row, deletion, loading, open }} />
        ))}
      </div>
      {hasNextPage && filter !== 'pending' && !loading && !error && (
        <button className="back-button" onClick={loadMore}>
          Показать ещё
        </button>
      )}
      {loading && <p role="status">Загружаем заявления…</p>}
      {!loading && !error && !visible.length && (
        <p>{query || filter !== 'all' ? 'Нет заявлений по выбранным условиям.' : 'У вас пока нет заявлений.'}</p>
      )}
      <div className="application-footer">
        {!!(total + pending.length) && (
          <button className="clear-applications" disabled={loading || deleting} onClick={() => setDeleteTarget('history')}>
            Очистить историю
          </button>
        )}
        {!!pending.length && <small>Заявления со статусом «На проверке» доступны до обновления страницы.</small>}
      </div>
    </>
  )
}

function UploadButtons({ dragging, disabled, start }: { dragging: boolean; disabled: boolean; start: () => void }) {
  return (
    <>
      <div className="application-list-heading">
        <h1>Обработка заявлений</h1>
        <button className="action-primary recognize-action" disabled={disabled} onClick={start}>
          <span className="recognize-icon" aria-hidden="true" />
          Новое заявление
        </button>
      </div>
      <button className={'application-drop-hint' + (dragging ? ' dragging' : '')} disabled={disabled} onClick={start}>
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
  open,
}: {
  row: ApplicationEntry
  deletion: Deletion
  loading: boolean
  open: Navigation['open']
}) {
  const { deleting, setDeleteTarget } = deletion
  return (
    <article className="application-entry" key={row.id}>
      <button
        className="application-row"
        disabled={deleting}
        onClick={() => {
          open(row.pending ? 'review' : 'saved', row.id)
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
        <small className={row.pending ? 'needs-review' : 'is-checked'}>{row.pending ? 'На проверке' : 'Проверено'}</small>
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

function DeleteApplicationsDialog({ deletion, loading }: { deletion: Deletion; loading: boolean }) {
  const { deleteDialog, setDeleteTarget, deleteTarget, deleting, deleteApplications } = deletion
  const clearingHistory = deleteTarget === 'history'
  return (
    <dialog
      className="delete-dialog"
      ref={deleteDialog}
      aria-labelledby="delete-application-title"
      aria-describedby="delete-application-description"
      onClose={() => setDeleteTarget(null)}
    >
      <h2 id="delete-application-title">{clearingHistory ? 'Очистить историю заявлений?' : 'Удалить заявление?'}</h2>
      <p id="delete-application-description">
        {clearingHistory
          ? 'Из вашей истории будут удалены все заявления, включая черновики и исходные файлы.'
          : `«${deleteTarget?.title ?? ''}» и его исходник будут удалены.`}
      </p>
      <form method="dialog" className="actions">
        <button autoFocus>Отмена</button>
        <button
          type="submit"
          className="danger"
          disabled={loading || deleting}
          onClick={() => {
            if (deleteTarget) void deleteApplications(deleteTarget)
          }}
        >
          {clearingHistory ? 'Подтвердить очистку' : 'Подтвердить удаление'}
        </button>
      </form>
    </dialog>
  )
}

function useApplicationWorkflow(setPending: RecognitionProps['setPending']) {
  const navigation = useApplicationNavigation()
  const { screen, selectedId, open } = navigation
  const [filter, setFilter] = useState<ArchiveFilter>('all')
  const [query, setQuery] = useState('')
  const archive = useApplicationArchive(query.trim(), screen === 'list' && filter !== 'pending')
  const deletion = useApplicationDeletion(setPending, archive.refresh)
  function reviewDocument(file: File, result: Recognition) {
    const entry = { ...result, file, id: crypto.randomUUID(), createdAt: new Date().toISOString() }
    setPending((rows) => [entry, ...rows])
    open('review', entry.id)
  }
  const upload = useRecognitionUpload({
    deleting: deletion.deleting,
    reviewDocument,
    setScreen: open,
    setError: deletion.setError,
  })
  const drop = useDocumentDrop(screen, upload.recognizing || deletion.deleting, upload.chooseDocument)
  function back() {
    upload.resetUpload()
    deletion.setError('')
    archive.refresh()
    open('list')
  }
  function saved() {
    setPending((rows) => rows.filter((row) => row.id !== selectedId))
    setFilter('all')
    setQuery('')
    open('saved', selectedId)
  }
  return { navigation, archive, deletion, upload, drop, filters: { filter, setFilter, query, setQuery }, back, saved }
}

function ApplicationSearch({ query, setQuery }: Pick<ListProps, 'query' | 'setQuery'>) {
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
