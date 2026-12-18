import type { Listing, PendingApplication, Recognition, SavedDetails } from './recognitionTypes'
import { useEffect, useMemo, useRef, useState, type Dispatch, type DragEvent, type SetStateAction } from 'react'
import { DocumentUpload, documentType, INVALID_UPLOAD, MAX_FILE_BYTES } from './DocumentUpload'
import { ApplicationIcon as Icon } from './ApplicationIcon'
import { api, errorMessage, request } from '../shared/api'
import { ApplicationReview, SavedApplication } from './ApplicationReview'
import '../recognition.css'

const archiveLimit = 40
type Screen = 'list' | 'upload' | 'review' | 'saved'

type RecognitionProps = {
  pending: PendingApplication[]; setPending: Dispatch<SetStateAction<PendingApplication[]>>
}

type RecognitionState = ReturnType<typeof useRecognition>

export default function DocumentRecognition(props: RecognitionProps) {
  const state = useRecognition(props)
  const { screen, dragDocument, dropDocument, setDragging, showList, error, setRefresh, file, recognizing,
    dragging, uploadError, chooseDocument, recognizeDocument, active, setPending, setFilter, openSaved, saved, loading } = state
  return <main className="application-workspace" onDragOver={dragDocument}
    onDragLeave={event => {
      if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false)
    }} onDrop={dropDocument}><div className="application-content">
      {screen !== 'list' && <button className="back-to-list back-button" onClick={showList}>Все заявления</button>}
      {error && <p role="alert">{error} <button onClick={() => setRefresh(n => n + 1)}>Повторить</button></p>}
      {screen === 'list' && <ApplicationList state={state} />}
      {screen === 'upload' && <DocumentUpload file={file} busy={recognizing} dragging={dragging}
        error={uploadError} choose={chooseDocument} recognize={recognizeDocument} />}
      {screen === 'review' && active && <ApplicationReview key={active.id} application={active}
        update={extracted => setPending(rows => rows.map(row => row.id === active.id ? { ...row, extracted } : row))}
        onSaved={() => { setPending(rows => rows.filter(row => row.id !== active.id)); setFilter('all'); openSaved(active.id) }} />}
      {screen === 'saved' && (saved ? <SavedApplication application={saved} /> : loading && <p role="status">Загружаем заявление…</p>)}
    </div>
    <DeleteApplicationsDialog state={state} />
  </main>
}

function useRecognition({ pending, setPending }: RecognitionProps) {
  const [screen, setScreen] = useState<Screen>('list')
  const [selectedId, select] = useState('')
  const [filter, setFilter] = useState<'all' | 'pending' | 'saved'>('all')
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const active = pending.find(record => record.id === selectedId)
  const archive = useArchive({ screen, selectedId, query, filter, error, setError })
  const { setOffset, setSaved } = archive
  const deletion = useApplicationDeletion({ pending, setPending, archive, setError })
  const { deleting } = deletion
  function showList() {
    setOffset(0)
    resetUpload()
    setError('')
    setScreen('list')
  }

  const { file, recognizing, uploadError, chooseDocument, recognizeDocument, resetUpload } =
    useRecognitionUpload({ deleting, reviewDocument, setScreen, setError })
  const { dragging, setDragging, dragDocument, dropDocument } = useDocumentDrop(screen, recognizing || deleting, chooseDocument)
  function reviewDocument(file: File, result: Recognition) {
    const entry = { ...result, file, id: crypto.randomUUID(), createdAt: new Date().toISOString() }
    setPending(rows => [entry, ...rows])
    select(entry.id); setScreen('review')
  }

  function openSaved(id: string) { select(id); setSaved(undefined); setScreen('saved') }

  return { ...archive, ...deletion, screen, setScreen, selectedId, select, filter, setFilter, query, setQuery, error,
    setError, active, showList, file, recognizing, uploadError, chooseDocument, recognizeDocument, dragging,
    setDragging, dragDocument, dropDocument, openSaved, pending, setPending }
}

function useArchive({ screen, selectedId, filter, query, error, setError }: {
  screen: Screen; selectedId: string; filter: string; query: string; error: string; setError: (message: string) => void
}) {
  const [saved, setSaved] = useState<SavedDetails>()
  const [records, setRecords] = useState<Listing[]>([])
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const hasMore = records.length < total
  async function loadArchive(signal: AbortSignal) {
    const response = await request('applications?offset=' + offset + '&limit=' + archiveLimit, { signal })
    const rows: Listing[] = await response.json()
    if (signal.aborted) return
    setTotal(Number(response.headers.get('X-Total-Count') ?? rows.length))
    setRecords(current => offset === 0 ? rows : [...current.slice(0, offset), ...rows])
  }

  useEffect(() => {
    if (!query.trim() || !hasMore || loading || error || screen !== 'list' || filter === 'pending') return
    setOffset(records.length)
  }, [records.length, query, hasMore, loading, error, screen, filter])
  useEffect(() => {
    if (screen !== 'list' && screen !== 'saved') return
    const controller = new AbortController()
    setLoading(true); setError('')
    if (screen === 'saved') setSaved(undefined)
    const loadingTask = screen === 'list'
      ? loadArchive(controller.signal)
      : api<SavedDetails>(`applications/${selectedId}`, { signal: controller.signal }).then(row => { if (!controller.signal.aborted) setSaved(row) })
    loadingTask.catch(e => { if (!controller.signal.aborted) setError(e.message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [screen, selectedId, refresh, offset])

  return { records, setRecords, total, hasMore, setOffset, loading, saved, setSaved, setRefresh }
}

function useApplicationDeletion({ pending, setPending, archive, setError }: RecognitionProps & {
  archive: ReturnType<typeof useArchive>; setError: (message: string) => void
}) {
  const { loading, records, setRecords, setOffset, setRefresh } = archive
  const [deleting, setDeleting] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<Pick<Listing, 'id' | 'title'> | 'history' | null>(null)
  const deleteDialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (deleteTarget && !deleteDialog.current?.open) deleteDialog.current?.showModal()
  }, [deleteTarget])

  async function deleteApplications(id?: string) {
    if (loading || deleting) return
    setDeleting(true)
    setError('')
    try {
      if (!id || records.some(row => row.id === id) || !pending.some(row => row.id === id)) {
        await api(id ? `applications/${id}` : 'applications', { method: 'DELETE' })
      }
      setOffset(0)
      setRecords(rows => id ? rows.filter(row => row.id !== id) : [])
      setPending(rows => id ? rows.filter(row => row.id !== id) : [])
      setRefresh(n => n + 1)
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setDeleting(false)
    }
  }

  return { deleteTarget, setDeleteTarget, deleting, deleteDialog, deleteApplications }
}

function buildEntries(pending: PendingApplication[], records: Listing[]) {
  const pendingIds = new Set(pending.map(row => row.id))
  const entries = [
    ...pending.map(row => ({ id: row.id, createdAt: row.createdAt, applicant: row.file.name, pending: true,
      title: row.templates.find(t => t.id === row.extracted?.template_id)?.title || 'Шаблон не выбран' })),
    ...records.filter(row => !pendingIds.has(row.id)).map(row => ({ ...row, pending: false }))
  ].sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt))
  return entries
}

function ApplicationList({ state }: { state: RecognitionState }) {
  const { pending, records, total, loading, deleting, filter, setFilter, query, setQuery, hasMore, setOffset, error,
    setError, setScreen, dragging, setDeleteTarget } = state
  const entries = useMemo(() => buildEntries(pending, records), [pending, records])
  const filters = [
    { key: 'all', label: 'Все', count: total + pending.length },
    { key: 'pending', label: 'На проверке', count: pending.length },
    { key: 'saved', label: 'Проверены', count: total }
  ] as const
  const term = query.trim().toLocaleLowerCase('ru')
  const filtered = entries.filter(row => filter === 'all' || row.pending === (filter === 'pending'))
  const visible = filtered.filter(row => [row.title, row.applicant, new Date(row.createdAt).toLocaleDateString('ru-RU')]
    .join(' ').toLocaleLowerCase('ru').includes(term))
  return <>
    <div className="application-list-heading">
      <h1>Обработка заявлений</h1>
      <button className="action-primary recognize-action" disabled={deleting} onClick={() => { setError(''); setScreen('upload') }}>
        <span className="recognize-icon" aria-hidden="true" />Новое заявление
      </button>
    </div>
    <button className={'application-drop-hint' + (dragging ? ' dragging' : '')} disabled={deleting} onClick={() => setScreen('upload')}>
      <Icon name="folder" /><strong>Перетащите заявление или выберите файл</strong>
      <small>JPG, PNG, DOCX, PDF, TXT до 12 МБ · Можно вставить текст</small>
    </button>
    <label className="application-search"><Icon name="search" /><input type="search" aria-label="Поиск по заявлениям"
      placeholder="Поиск по заявителю, названию или дате" value={query} onChange={event => setQuery(event.target.value)} /></label>
    <div className="library-tabs" role="group" aria-label="Статус заявления">
      {filters.map(tab => <button key={tab.key} aria-pressed={filter === tab.key} onClick={() => setFilter(tab.key)}>
        {tab.label}<span>{tab.count}</span></button>)}
    </div>
    <div className="application-list">{visible.map(row =>
      <ApplicationRow key={row.id} row={row} state={state} />)}</div>
    {hasMore && filter !== 'pending' && !loading && !query.trim() &&
      <button className="back-button" onClick={() => setOffset(records.length)}>Показать ещё</button>}
    {loading && <p role="status">Загружаем заявления…</p>}
    {!loading && !error && !visible.length && <p>{query || filter !== 'all' ? 'Нет заявлений по выбранным условиям.' : 'У вас пока нет заявлений.'}</p>}
    <div className="application-footer">
      {entries.length > 0 && <button className="clear-applications" disabled={loading || deleting}
        onClick={() => setDeleteTarget('history')}>Очистить историю</button>}
      {pending.length > 0 && <small>Заявления со статусом «На проверке» доступны до обновления страницы.</small>}
    </div>
  </>
}

function ApplicationRow({ row, state }: { row: Listing & { pending: boolean }; state: RecognitionState }) {
  const { deleting, select, setScreen, openSaved, loading, setDeleteTarget } = state
  return <article className="application-entry" key={row.id}>
    <button className="application-row" disabled={deleting} onClick={() => {
      if (row.pending) { select(row.id); setScreen('review') } else openSaved(row.id)
    }}><span className="application-symbol"><Icon name="document" /></span>
      <span className="application-title"><strong>{row.title}</strong>{row.applicant}</span>
      <time dateTime={row.createdAt}>{new Date(row.createdAt).toLocaleDateString('ru-RU')}</time>
      <small className={row.pending ? 'needs-review' : 'is-checked'}>{row.pending ? 'На проверке' : 'Проверено'}</small>
    </button>
    <button className="delete-application" disabled={loading || deleting}
      aria-label={`Удалить заявление «${row.title}»`} title="Удалить заявление"
      onClick={() => setDeleteTarget(row)}><Icon name="delete" /></button>
  </article>
}

function DeleteApplicationsDialog({ state }: { state: RecognitionState }) {
  const { deleteDialog, setDeleteTarget, deleteTarget, loading, deleting, deleteApplications } = state
  const clearingHistory = deleteTarget === 'history'
  return <dialog className="delete-dialog" ref={deleteDialog} aria-labelledby="delete-application-title"
    aria-describedby="delete-application-description" onClose={() => setDeleteTarget(null)}>
    <h2 id="delete-application-title">{clearingHistory ? 'Очистить историю заявлений?' : 'Удалить заявление?'}</h2>
    <p id="delete-application-description">{clearingHistory
      ? 'Из вашей истории будут удалены все заявления, включая черновики и исходные файлы.'
      : `«${deleteTarget?.title ?? ''}» и его исходник будут удалены.`}</p>
    <form method="dialog" className="actions">
      <button autoFocus>Отмена</button>
      <button type="submit" className="danger" disabled={loading || deleting} onClick={() => {
        if (deleteTarget) void deleteApplications(deleteTarget === 'history' ? undefined : deleteTarget.id)
      }}>{clearingHistory ? 'Подтвердить очистку' : 'Подтвердить удаление'}</button>
    </form>
  </dialog>
}

type UploadActions = {
  deleting: boolean
  reviewDocument: (file: File, result: Recognition) => void
  setScreen: (screen: Screen) => void
  setError: (message: string) => void
}

function useRecognitionUpload({ deleting, reviewDocument, setScreen, setError }: UploadActions) {
  const [file, setFile] = useState<File>()
  const [recognizing, setRecognizing] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const recognition = useRef<AbortController | null>(null)
  useEffect(() => () => recognition.current?.abort(), [])

  function resetUpload() {
    recognition.current?.abort()
    recognition.current = null
    setRecognizing(false)
    setFile(undefined)
    setUploadError('')
  }

  function chooseDocument(files: FileList | null, startImmediately = false) {
    if (recognition.current || deleting || !files?.length) return
    const source = readUpload(files)
    setError('')
    setScreen('upload')
    setUploadError(source ? '' : INVALID_UPLOAD)
    setFile(source)
    if (source && startImmediately) void recognizeDocument(source)
  }

  async function recognizeDocument(file: File) {
    if (recognition.current) return
    const controller = new AbortController()
    recognition.current = controller
    setRecognizing(true)
    setUploadError('')
    try {
      const result = await recognizeFile(file, controller.signal)
      if (!controller.signal.aborted) reviewDocument(file, result)
    } catch (e) {
      if (!controller.signal.aborted) setUploadError(errorMessage(e))
    } finally {
      if (recognition.current === controller) {
        recognition.current = null
        setRecognizing(false)
      }
    }
  }
  return { file, recognizing, uploadError, chooseDocument, recognizeDocument, resetUpload }
}

function useDocumentDrop(screen: Screen, disabled: boolean, chooseDocument: ReturnType<typeof useRecognitionUpload>['chooseDocument']) {
  const [dragging, setDragging] = useState(false)
  function dragDocument(event: DragEvent<HTMLElement>) {
    if (!event.dataTransfer.types.includes('Files')) return
    event.preventDefault()
    const canDrop = (screen === 'list' || screen === 'upload') && !disabled
    event.dataTransfer.dropEffect = canDrop ? 'copy' : 'none'
    setDragging(canDrop)
  }

  function dropDocument(event: DragEvent<HTMLElement>) {
    if (!event.dataTransfer.types.includes('Files')) return
    event.preventDefault()
    setDragging(false)
    if (screen !== 'list' && screen !== 'upload') return
    chooseDocument(event.dataTransfer.files, true)
  }
  return { dragging, setDragging, dragDocument, dropDocument }
}

function readUpload(files: FileList) {
  const file = files[0]
  const type = documentType(file)
  if (files.length !== 1 || !type || !file.size || file.size > MAX_FILE_BYTES) return
  return new File([file], file.name, { type })
}

function recognizeFile(file: File, signal: AbortSignal) {
  return api<Recognition>('recognition', {
    method: 'POST', headers: { 'Content-Type': file.type }, body: file, signal
  })
}
