import { useEffect, useRef, useState, type Dispatch, type DragEvent, type SetStateAction } from 'react'
import { api } from './api'
import { ApplicationReview, SavedApplication, type Extraction, type SavedDetails } from './ApplicationReview'
import './recognition.css'

const INVALID_UPLOAD = 'Выберите один файл JPG, PNG, DOCX, PDF или TXT размером до 12 МБ.'
const MAX_FILE_BYTES = 12 * 1024 * 1024
const FILE_TYPES = new Map([
  ['.jpg', 'image/jpeg'], ['.jpeg', 'image/jpeg'], ['.png', 'image/png'],
  ['.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'],
  ['.pdf', 'application/pdf'], ['.txt', 'text/plain'],
])
const ACCEPTED_FILES = [...FILE_TYPES.keys()].join(',')

export function documentType(file: File) {
  return FILE_TYPES.get(file.name.slice(file.name.lastIndexOf('.')).toLowerCase())
    ?? (['image/jpeg', 'image/png'].includes(file.type) ? file.type : undefined)
}

export type Template = { id: string; revision: number; title: string }
export type TextBlock = { text: string; corners: [number, number][] }
type Recognition = { templates: Template[]; blocks: TextBlock[]; extracted: Extraction | null; notice: string }
export type PendingApplication = Recognition & { id: string; file: File; createdAt: string }
type Listing = { id: string; title: string; createdAt: string; applicant?: string }
type Screen = 'list' | 'upload' | 'review' | 'saved'

export function DocumentRecognition({ pending, setPending }: {
  pending: PendingApplication[]; setPending: Dispatch<SetStateAction<PendingApplication[]>>
}) {
  const [screen, setScreen] = useState<Screen>('list')
  const [selectedId, select] = useState('')
  const [saved, setSaved] = useState<SavedDetails>()
  const [records, setRecords] = useState<Listing[]>([])
  const [filter, setFilter] = useState<'all' | 'pending' | 'saved'>('all')
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<Pick<Listing, 'id' | 'title'> | 'history' | null>(null)
  const deleteDialog = useRef<HTMLDialogElement>(null)
  const [refresh, setRefresh] = useState(0)
  const [file, setFile] = useState<File>()
  const [dragging, setDragging] = useState(false)
  const [recognizing, setRecognizing] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const recognition = useRef<AbortController | null>(null)
  const active = pending.find(record => record.id === selectedId)
  const clearingHistory = deleteTarget === 'history'
  useEffect(() => () => recognition.current?.abort(), [])
  useEffect(() => {
    if (deleteTarget && !deleteDialog.current?.open) deleteDialog.current?.showModal()
  }, [deleteTarget])

  useEffect(() => {
    if (screen !== 'list' && screen !== 'saved') return
    const controller = new AbortController()
    setLoading(true); setError('')
    if (screen === 'saved') setSaved(undefined)
    const request = screen === 'list'
      ? api<Listing[]>('applications', { signal: controller.signal }).then(rows => { if (!controller.signal.aborted) setRecords(rows) })
      : api<SavedDetails>(`applications/${selectedId}`, { signal: controller.signal }).then(row => { if (!controller.signal.aborted) setSaved(row) })
    request.catch(e => { if (!controller.signal.aborted) setError(e.message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [screen, selectedId, refresh])

  function showList() {
    recognition.current?.abort()
    recognition.current = null
    setRecognizing(false)
    setFile(undefined)
    setUploadError('')
    setError('')
    setScreen('list')
  }

  function chooseDocument(files: FileList | null, startImmediately = false) {
    if (recognition.current || deleting || !files?.length) return
    const file = files[0]
    setError('')
    setScreen('upload')
    if (files.length !== 1 || !documentType(file) || !file.size || file.size > MAX_FILE_BYTES) {
      setFile(undefined)
      setUploadError(INVALID_UPLOAD)
      return
    }
    setUploadError('')
    const source = new File([file], file.name, { type: documentType(file) })
    setFile(source)
    if (startImmediately) void recognizeDocument(source)
  }

  async function recognizeDocument(file: File) {
    if (recognition.current) return
    const controller = new AbortController()
    recognition.current = controller
    setRecognizing(true)
    setUploadError('')
    try {
      const result = await api<Recognition>('recognition', {
        method: 'POST', headers: { 'Content-Type': documentType(file)! }, body: file, signal: controller.signal
      })
      if (!controller.signal.aborted) reviewDocument(file, result)
    } catch (e) {
      if (!controller.signal.aborted) setUploadError((e as Error).message)
    } finally {
      if (recognition.current === controller) {
        recognition.current = null
        setRecognizing(false)
      }
    }
  }

  function dragDocument(event: DragEvent<HTMLElement>) {
    if (!event.dataTransfer.types.includes('Files')) return
    event.preventDefault()
    const canDrop = (screen === 'list' || screen === 'upload') && !recognizing && !deleting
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

  function reviewDocument(file: File, result: Recognition) {
    const entry = { ...result, file, id: crypto.randomUUID(), createdAt: new Date().toISOString() }
    setPending(rows => [entry, ...rows])
    select(entry.id); setScreen('review')
  }

  function openSaved(id: string) { select(id); setSaved(undefined); setScreen('saved') }

  async function deleteApplications(id?: string) {
    if (loading || deleting) return
    setDeleting(true)
    setError('')
    try {
      if (!id || records.some(row => row.id === id) || !pending.some(row => row.id === id)) {
        await api(id ? `applications/${id}` : 'applications', { method: 'DELETE' })
      }
      setRecords(rows => id ? rows.filter(row => row.id !== id) : [])
      setPending(rows => id ? rows.filter(row => row.id !== id) : [])
      setRefresh(n => n + 1)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setDeleting(false)
    }
  }

  const entries = [
    ...pending.map(row => ({ id: row.id, createdAt: row.createdAt, applicant: row.file.name, pending: true,
      title: row.templates.find(t => t.id === row.extracted?.template_id)?.title || 'Шаблон не выбран' })),
    ...records.filter(row => !pending.some(draft => draft.id === row.id)).map(row => ({ ...row, pending: false }))
  ].sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt))
  const filters = [
    { key: 'all', label: 'Все', count: entries.length },
    { key: 'pending', label: 'На проверке', count: pending.length },
    { key: 'saved', label: 'Проверены', count: entries.length - pending.length }
  ] as const
  const filtered = entries.filter(row => filter === 'all' || row.pending === (filter === 'pending'))
  const visible = filtered.filter(row => [row.title, row.applicant, new Date(row.createdAt).toLocaleDateString('ru-RU')]
    .join(' ').toLocaleLowerCase('ru').includes(query.trim().toLocaleLowerCase('ru')))
  return <main className="application-workspace" onDragOver={dragDocument}
    onDragLeave={event => {
      if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false)
    }} onDrop={dropDocument}><div className="application-content">
    {screen !== 'list' && <button className="back-to-list back-button" onClick={showList}>Все заявления</button>}
    {error && <p role="alert">{error} <button onClick={() => setRefresh(n => n + 1)}>Повторить</button></p>}
    {screen === 'list' && <>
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
        <article className="application-entry" key={row.id}>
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
        </article>)}</div>
      {loading && <p role="status">Загружаем заявления…</p>}
      {!loading && !error && !visible.length && <p>{query || filter !== 'all' ? 'Нет заявлений по выбранным условиям.' : 'У вас пока нет заявлений.'}</p>}
      <div className="application-footer">
      {entries.length > 0 && <button className="clear-applications" disabled={loading || deleting}
        onClick={() => setDeleteTarget('history')}>Очистить историю</button>}
      {pending.length > 0 && <small>Заявления со статусом «На проверке» доступны до обновления страницы.</small>}
      </div>
    </>}
    {screen === 'upload' && <DocumentUpload file={file} busy={recognizing} dragging={dragging}
      error={uploadError} choose={chooseDocument} recognize={recognizeDocument} />}
    {screen === 'review' && active && <ApplicationReview key={active.id} application={active}
      update={extracted => setPending(rows => rows.map(row => row.id === active.id ? { ...row, extracted } : row))}
      onSaved={() => { setPending(rows => rows.filter(row => row.id !== active.id)); setFilter('all'); openSaved(active.id) }} />}
    {screen === 'saved' && (saved ? <SavedApplication application={saved} /> : loading && <p role="status">Загружаем заявление…</p>)}
  </div>
    <dialog className="delete-dialog" ref={deleteDialog} aria-labelledby="delete-application-title"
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
  </main>
}

function DocumentUpload({ file, busy, dragging, error, choose, recognize }: {
  file?: File; busy: boolean; dragging: boolean; error: string
  choose: (files: FileList | null) => void; recognize: (file: File) => void
}) {
  const picker = useRef<HTMLInputElement>(null)
  const [textMode, setTextMode] = useState(false)
  const [text, setText] = useState('')
  useEffect(() => { if (file) setTextMode(false) }, [file])
  const useText = textMode && !busy
  return <section className="application-panel upload-panel"><h1>Новое заявление</h1>
    <div className="management-tabs">
      <button disabled={busy} aria-pressed={!textMode} onClick={() => setTextMode(false)}>Файл или фото</button>
      <button disabled={busy} aria-pressed={textMode} onClick={() => setTextMode(true)}>Вставить текст</button>
    </div>
    {useText ? <textarea aria-label="Текст заявления" placeholder="Вставьте текст заявления…" rows={12}
      value={text} onChange={event => setText(event.target.value)} /> : <>
    <div className={'photo-drop' + (dragging ? ' dragging' : '')}>
      <input hidden ref={picker} type="file" accept={ACCEPTED_FILES} onChange={e => { choose(e.target.files); e.target.value = '' }} />
      {busy ? <div className="scan-status" role="status">
        <div className="scan-sheet" aria-hidden="true"><span className="scan-line" /></div>
        <strong>Распознаём документ…</strong>
      </div> : <>
        <span className="upload-photo-icon" aria-hidden="true" />
        <strong>Перетащите файл сюда</strong><span>или выберите файл на компьютере</span>
        <button onClick={() => picker.current?.click()}><Icon name="folder" />Выбрать файл</button>
        <small>JPG, JPEG, PNG, DOCX, PDF, TXT · до 12 МБ</small>
      </>}
    </div>
    {file && <div className="attached-photo"><Icon name="document" /><div><strong>{file.name}</strong><small>Файл прикреплён</small></div>
      <span className="is-checked" aria-hidden="true">✓</span></div>}
    </>}
    {useText && <small>{text.length.toLocaleString('ru-RU')} из 60 000 символов</small>}
    {error && <p role="alert">{error}</p>}
    <button className="action-primary upload-submit recognize-action" disabled={busy || (textMode ? !text.trim() || text.length > 60000 : !file)}
      onClick={() => {
        if (textMode) recognize(new File([text], 'Заявление.txt', { type: 'text/plain' }))
        else if (file) recognize(file)
      }}>
      <span className="recognize-icon" aria-hidden="true" />
      Распознать документ</button>
  </section>
}

function Icon({ name }: { name: 'folder' | 'document' | 'search' | 'delete' }) {
  const paths = {
    folder: 'M3 19V6h6l2 2h9v3 M3 19l3-8h16l-3 8z',
    document: 'M5 3h10l4 4v14H5z M14 3v5h5 M8 12h8 M8 16h6',
    search: 'M16 16l5 5 M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',
    delete: 'M3 6h18 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7'
  }
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round"
    strokeLinejoin="round" aria-hidden="true"><path d={paths[name]} /></svg>
}
