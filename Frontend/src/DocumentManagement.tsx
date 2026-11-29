import { useEffect, useState } from 'react'
import { api, post } from './api'
import { KnowledgeBase } from './KnowledgeBase'
import { TemplateEditor, type EditorData } from './TemplateEditor'
import { DocumentListSkeleton, ExpandableTitle } from './DocumentList'
import './templates.css'

type Template = { id: string; title: string; filename: string; revision: number }
type Source = { id: string; title: string; filename: string; url: string; template?: string }
type TemplateListItem = { kind: 'library'; item: Template } | { kind: 'catalog'; item: Source }
const titleCollator = new Intl.Collator('ru', { sensitivity: 'base', numeric: true })

export function DocumentManagement({ back }: { back: () => void }) {
  const [section, setSection] = useState<'kb' | 'templates'>('kb')
  const [editor, setEditor] = useState<EditorData>()
  if (editor) return <TemplateEditor key={editor.id} initial={editor} close={() => setEditor(undefined)} />
  return <main className="management"><div className="management-title-row">
    <div className="management-title-block"><h1>Управление документами</h1></div>
    <div className="management-back-block"><button onClick={back}>← К чату</button></div>
  </div>
    <div className="management-tabs">
      <button aria-pressed={section === 'kb'} onClick={() => setSection('kb')}>База знаний</button>
      <button aria-pressed={section === 'templates'} onClick={() => setSection('templates')}>Шаблоны документов</button>
    </div>
    {section === 'kb' ? <KnowledgeBase /> : <TemplateLibrary edit={setEditor} />}
  </main>
}

function TemplateLibrary({ edit }: { edit: (data: EditorData) => void }) {
  const [view, setView] = useState<'library' | 'portal' | 'all'>('library')
  const [library, setLibrary] = useState<Template[]>([])
  const [sources, setSources] = useState<Source[]>([])
  const [search, setSearch] = useState('')
  const [refresh, setRefresh] = useState(0)
  const [loading, setLoading] = useState(true)
  const [opening, setOpening] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    const options = { signal: controller.signal }
    setLoading(true); setError('')
    const failures: string[] = []
    Promise.all([
      api<Template[]>('templates', options).then(setLibrary)
        .catch(e => { if (!options.signal.aborted) failures.push((e as Error).message) }),
      api<Source[]>('templates/catalog', options).then(setSources)
        .catch(e => { if (!options.signal.aborted) failures.push((e as Error).message) })
    ]).then(() => {
      if (!options.signal.aborted && failures.length) setError(failures.join(' · '))
    })
      .finally(() => { if (!options.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [refresh])

  async function open(id: string, source?: Source) {
    setOpening(true); setError('')
    try {
      if (source && !source.template) {
        id = (await api<{ id: string }>(`templates/catalog/${source.id}/import`, post())).id
      }
      edit(await api<EditorData>(`templates/${id}/editor`))
    } catch (e) { setError((e as Error).message) }
    finally { setOpening(false) }
  }

  const query = search.trim().toLocaleLowerCase()
  const matchesSearch = (item: Template | Source) =>
    (item.title + ' ' + item.filename).toLocaleLowerCase().includes(query)
  const libraryItems: TemplateListItem[] = library.filter(matchesSearch)
    .map(item => ({ kind: 'library', item }))
  const portalItems: TemplateListItem[] = sources.filter(item => !item.template && matchesSearch(item))
    .map(item => ({ kind: 'catalog', item }))
  const items = (view === 'library' ? libraryItems : view === 'portal' ? portalItems : [...libraryItems, ...portalItems])
    .sort((a, b) => titleCollator.compare(a.item.title, b.item.title) ||
      titleCollator.compare(a.item.filename, b.item.filename) || a.kind.localeCompare(b.kind))
  const rows = items.map(entry => entry.kind === 'library'
    ? <div className="row template-list-row" key={'library:' + entry.item.id}>
      <div className="template-list-content">
        <ExpandableTitle title={entry.item.title} />
        <small>{entry.item.filename} · {entry.item.revision
          ? <span className="template-added-status">Доступен в чате</span> : 'Черновик'}</small>
        <div className="actions template-list-actions">
          <button disabled={opening} onClick={() => open(entry.item.id)}>Открыть редактор</button>
        </div>
      </div>
    </div>
    : <div className="row template-list-row" key={'catalog:' + entry.item.id}>
      <div className="template-list-content">
        <ExpandableTitle title={entry.item.title} />
        <small>{entry.item.filename}</small>
        <div className="actions template-list-actions">
          <a href={entry.item.url} target="_blank" rel="noreferrer">Скачать бланк</a>
          <button disabled={opening} onClick={() => open('', entry.item)}>Составить шаблон</button>
        </div>
      </div>
    </div>)
  return <section className="kb">
    <div className="actions">
      <button disabled={opening} aria-pressed={view === 'library'} onClick={() => setView('library')}>В библиотеке</button>
      <button disabled={opening} aria-pressed={view === 'portal'} onClick={() => setView('portal')}>Бланки МФЦ</button>
      <button disabled={opening} aria-pressed={view === 'all'} onClick={() => setView('all')}>Все</button>
    </div>
    <input className="kb-search" type="search" aria-label="Поиск шаблонов" placeholder="Поиск по названию или имени файла"
      value={search} onChange={e => setSearch(e.target.value)} />
    {error && <p role="alert">{error} <button onClick={() => setRefresh(n => n + 1)}>Повторить</button></p>}
    {loading ? <DocumentListSkeleton /> : items.length ? rows : !error && <p>
      {view === 'portal' && sources.length ? 'Все бланки МФЦ уже добавлены.' : 'Документы не найдены.'}
    </p>}
  </section>
}
