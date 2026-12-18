import { searchDelayMs } from '../shared/useResource'
import { Pagination } from '../shared/Pagination'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api, errorMessage, post } from '../shared/api'
import { DocumentAction, DocumentListSkeleton, DocumentRow } from './DocumentList'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import { DocumentPreview } from './DocumentPreview'
import { useSessionState } from '../shared/sessionState'

const EDITABLE_DOCUMENT_REQUIRED = 'Выберите хотя бы один изменяемый документ.'
const DOCUMENT_PROCESSING_FAILED = 'Не удалось обработать документ.'

type DocumentTitle = { id: string; title: string; filename: string }
type Entry = DocumentTitle & { fromPortal: false; date?: string; effectiveDate?: string; targetTitles: string[]; status: string; errorCode?: string }
type Candidate = DocumentTitle & { fromPortal: true; canImport: boolean; otherCopy: boolean }
type Catalog = { items: (Entry | Candidate)[]; libraryCount: number; portalCount: number; sync?: { error?: string } }
const pageSize = 30
const retryDelayMs = 5000
const states: Record<string, string> = {
  queued: 'В очереди', indexing: 'Обрабатывается', ready: 'В базе', deleting: 'Удаляется', failed: 'Не добавлен'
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
  invalid_pdf: 'Файл не является PDF.', conversion_failed: 'Не удалось прочитать PDF. Проверьте файл и защиту паролем.',
  portal_changed: 'На портале появилась другая версия. Дождитесь обновления каталога.',
  download_failed: 'Не удалось скачать документ с портала.', index_failed: 'Ошибка индексации. Попробуйте загрузить документ ещё раз.'
}

function useLibrary(storageKey: string) {
  const [tab, setTab] = useSessionState<'library' | 'portal' | 'all'>(storageKey + '.kb.tab', 'library')
  const [offset, setOffset] = useState(0)
  const [revision, refresh] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [removing, setRemoving] = useState('')
  const [search, setSearch] = useSessionState(storageKey + '.kb.search', '')
  const { adding, setAdding, amends, setAmends, preview, setPreview, dialog, openForm } = useDocumentDialog(setError)
  const query = search.trim()
  const { catalog, loading, loadError } = useKnowledgePage({ query, tab, offset, revision, setOffset })

  async function change(action: () => Promise<unknown>) {
    setBusy(true)
    setError('')
    try { await action(); refresh(value => value + 1) }
    catch (err) { setError(errorMessage(err)) }
    finally { setBusy(false) }
  }

  function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const date = data.get('date') || null
    const targetIds = data.getAll('targetIds')
    if (amends && !targetIds.length) {
      setError(EDITABLE_DOCUMENT_REQUIRED)
      return
    }
    void change(async () => {
      if (adding === 'upload') {
        if (typeof date === 'string') data.set('effectiveDate', date)
        await api('kb/upload', { method: 'POST', body: data })
      }
      else if (adding) await api('kb/import', post({
        catalogId: adding.id, date, effectiveDate: date, targetIds
      }))
      dialog.current?.close()
      setOffset(0)
      setTab('library')
    })
  }

  return { tab, setTab, offset, setOffset, busy, error, removing, setRemoving, search, setSearch,
    adding, setAdding, amends, setAmends, preview, setPreview, dialog, openForm, query, catalog, loading, loadError, change, upload }
}

type LibraryState = ReturnType<typeof useLibrary>

function LibraryDocument({ doc, state }: { doc: Entry; state: LibraryState }) {
  const { setPreview, busy, removing, setRemoving, change } = state
  const openPreview = doc.status === 'ready'
    ? () => setPreview({ path: `kb/documents/${doc.id}/file`, title: doc.title }) : undefined
  return <DocumentRow key={'library:' + doc.id} title={doc.title} onOpen={openPreview} details={<>
    <small className="kb-filename" title={doc.filename}>{doc.filename}</small>
    <small>{doc.date || doc.effectiveDate || 'Дата не указана'} · <span className={'document-state state-' + doc.status}>
      {states[doc.status]}</span></small>
    {doc.errorCode && <p role="alert">{errors[doc.errorCode] || DOCUMENT_PROCESSING_FAILED}</p>}
    {doc.date && doc.effectiveDate && doc.date !== doc.effectiveDate && <small>Вступает в силу {doc.effectiveDate}</small>}
    {doc.targetTitles?.length > 0 && <small>Изменяет: {doc.targetTitles.join(', ')}</small>}
  </>} titleActions={['ready', 'failed'].includes(doc.status) && <>
    {openPreview && <DocumentAction icon="preview" label="Просмотреть документ" onClick={openPreview} />}
    <DocumentAction icon="delete" label="Удалить" disabled={busy || removing === doc.id}
      onClick={() => setRemoving(doc.id)} />
  </>}
    actions={removing === doc.id && <>
      <button disabled={busy} onClick={() => void change(async () => {
        await api('kb/documents/' + doc.id, { method: 'DELETE' }); setRemoving('')
      })}>Подтвердить удаление</button><button onClick={() => setRemoving('')}>Отмена</button>
    </>} />
}

function PortalDocument({ doc, state }: { doc: Candidate; state: LibraryState }) {
  const { setPreview, busy, openForm } = state
  const openPreview = () => setPreview({ path: `kb/catalog/${doc.id}/file`, title: doc.title })
  return <DocumentRow key={'portal:' + doc.id} title={doc.title} onOpen={openPreview} details={<>
    <small className="kb-filename" title={doc.filename}>{doc.filename}</small>
    <small><span className="document-state">Портал</span></small>
    {doc.otherCopy && <small>В базе есть другая редакция этого документа.</small>}
  </>} titleActions={<>
    <DocumentAction icon="preview" label="Просмотреть документ" onClick={openPreview} />
    <button className="import-pdf" disabled={busy || !doc.canImport}
      onClick={() => openForm(doc)}>{doc.canImport ? 'Добавить' : 'PDF не проверен'}</button>
  </>} />
}

export function KnowledgeBase({ storageKey }: { storageKey: string }) {
  const state = useLibrary(storageKey)
  const { tab, setTab, offset, setOffset, busy, error, setRemoving, search, setSearch, adding,
    preview, setPreview, openForm, query, catalog, loading, loadError } = state
  const visible = catalog.items
  const counts = { library: catalog.libraryCount, portal: catalog.portalCount, all: catalog.libraryCount + catalog.portalCount }
  const filters = [
    { key: 'library', label: 'В базе', count: counts.library },
    { key: 'portal', label: 'С портала', count: counts.portal },
    { key: 'all', label: 'Все', count: counts.all },
  ] as const

  function emptyMessage() {
    if (query) return 'Документы не найдены.'
    if (tab !== 'portal') return 'Документов пока нет.'
    return 'Нет новых документов с портала.'
  }

  return <section className="kb">
    {preview && <DocumentPreview key={preview.path} path={preview.path} title={preview.title}
      format="pdf" close={() => setPreview(undefined)} />}
    <div className="document-tools">
      <div className="history-search">
        <Icon name="search" />
        <input type="search" aria-label="Поиск по документам" placeholder="Поиск по названию или файлу"
          value={search} onChange={event => { setRemoving(''); setOffset(0); setSearch(event.target.value) }} />
      </div>
      <button className="primary" disabled={busy} onClick={() => openForm('upload')}>
        <Icon name="plus" />Добавить PDF
      </button>
    </div>
    <div className="library-tabs" role="group" aria-label="Источник документов">
      {filters.map(filter => <button key={filter.key} aria-pressed={tab === filter.key}
        onClick={() => { setRemoving(''); setOffset(0); setTab(filter.key) }}>
        {filter.label}{!loading && <span>{filter.count}</span>}
      </button>)}
    </div>
    {(error || loadError) && !adding && <p role="alert">{error || loadError}</p>}
    <DocumentUploadDialog state={state} />
    {tab !== 'library' && catalog.sync?.error && <p role="status">{catalog.sync.error}</p>}
    {loading ? <DocumentListSkeleton /> : visible.length
      ? <div className="knowledge-list">{visible.map(doc => doc.fromPortal
        ? <PortalDocument key={'portal:' + doc.id} doc={doc} state={state} />
        : <LibraryDocument key={'library:' + doc.id} doc={doc} state={state} />)}</div>
      : <p className="document-empty">{emptyMessage()}</p>}
    {!loading && <Pagination label="Страницы документов" page={offset / pageSize + 1}
      pageCount={Math.ceil(counts[tab] / pageSize)} onChange={page => setOffset((page - 1) * pageSize)} />}
  </section>
}

function AmendmentTargets() {
  const [targets, setTargets] = useState<DocumentTitle[]>([])
  const [loaded, setLoaded] = useState(false)
  const [offset, setOffset] = useState(0)
  const [more, setMore] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    api<DocumentTitle[]>('kb/targets?offset=' + offset + '&limit=' + pageSize, { signal })
      .then(page => {
        if (signal.aborted) return
        setLoaded(true)
        setTargets(previous => [...previous, ...page])
        setMore(page.length === pageSize)
      })
      .catch(error => { if (!signal.aborted) setError(error.message) })
    return () => controller.abort()
  }, [offset])

  return <fieldset><legend>Изменяемые документы</legend>
    {loaded && !targets.length && <p>Пока нет проиндексированных документов.</p>}
    {targets.map(doc => <label className="kb-choice" key={doc.id}>
      <input name="targetIds" type="checkbox" value={doc.id} />{doc.title} · {doc.filename}
    </label>)}
    {error && <p role="alert">{error}</p>}
    {more && <button type="button" onClick={() => { setMore(false); setOffset(offset + pageSize) }}>Показать ещё</button>}
  </fieldset>
}

function useKnowledgePage({ query, tab, offset, revision, setOffset }: {
  query: string; tab: string; offset: number; revision: number; setOffset: (offset: number) => void
}) {
  const [catalog, setCatalog] = useState<Catalog>({ items: [], libraryCount: 0, portalCount: 0 })
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const params = new URLSearchParams({ section: tab, search: query, limit: String(pageSize), offset: String(offset) })
  const url = 'kb/browse?' + params

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    setLoading(true)
    setLoadError('')
    async function watch() {
      while (!signal.aborted) {
        try {
          const result = await api<Catalog>(url, { signal })
          if (signal.aborted) return
          if (!result.items.length && offset > 0) {
            setOffset(0)
            return
          }
          setLoadError('')
          setCatalog(result)
          setLoading(false)
          await api('kb/changes', { signal })
        } catch (err) {
          if (signal.aborted) return
          setLoadError(errorMessage(err))
          setLoading(false)
          await new Promise(resolve => setTimeout(resolve, retryDelayMs))
        }
      }
    }
    const timer = window.setTimeout(() => void watch(), query ? searchDelayMs : 0)
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [url, offset, revision, query, setOffset])

  return { catalog, loading, loadError }
}

function useDocumentDialog(setError: (message: string) => void) {
  const [adding, setAdding] = useState<Candidate | 'upload' | null>(null)
  const [amends, setAmends] = useState(false)
  const [preview, setPreview] = useState<{ path: string; title: string }>()
  const dialog = useRef<HTMLDialogElement>(null)

  function openForm(source: Candidate | 'upload') {
    setAdding(source)
    setAmends(false)
    setError('')
    dialog.current?.showModal()
  }
  return { adding, setAdding, amends, setAmends, preview, setPreview, dialog, openForm }
}

function DocumentUploadDialog({ state }: { state: LibraryState }) {
  const { dialog, setAdding, busy, adding, upload, amends, setAmends, error } = state
  return <dialog ref={dialog} className="kb-upload" aria-labelledby="kb-upload-title"
    onClose={() => setAdding(null)} onCancel={event => { if (busy) event.preventDefault() }}>
    {adding && <form onSubmit={upload}>
      <h2 id="kb-upload-title">Добавление документа</h2>
      {adding === 'upload' ? <>
        <label>Файл PDF до 48 МБ<input name="file" type="file" accept=".pdf,application/pdf" required /></label>
        <label>Название документа<input name="title" maxLength={500} required /></label>
      </> : <><strong>{adding.title}</strong><small className="kb-filename" title={adding.filename}>{adding.filename}</small></>}
      <label>Дата документа (вступления в силу)<input name="date" type="date" required={adding === 'upload'} /></label>
      <label className="kb-choice"><input type="checkbox" checked={amends}
        onChange={event => setAmends(event.target.checked)} />Вносит изменения в существующий документ</label>
      {amends && <AmendmentTargets />}
      {error && <p role="alert">{error}</p>}
      <div className="actions"><button type="button" disabled={busy} onClick={() => dialog.current?.close()}>Отмена</button>
        <button className="primary" disabled={busy}>Добавить</button></div>
    </form>}
  </dialog>
}
