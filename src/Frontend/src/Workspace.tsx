import { useEffect, useRef, useState, type ReactNode } from 'react'
import { api, post, stream, type Account, type Chat, type ChatSource, type IntentChoice, type Turn } from './api'
import { WorkspaceNavigation, type Page } from './WorkspaceNavigation'
import { WorkspaceIcon as Icon } from './WorkspaceIcon'
import { Greeting, Suggestions, type Example } from './ChatWelcome'
import { ProfilePage } from './Profile'
import { Management } from './Management'
import { DocumentManagement } from './DocumentManagement'
import { DocumentRecognition, type PendingApplication } from './DocumentRecognition'
import { DocumentCard } from './DocumentCard'
import { MarkdownText } from './MarkdownText'
import { useSessionState } from './sessionState'
const modes = [
  { value: 'auto', label: 'Авто', icon: 'auto' },
  { value: 'question', label: 'Вопрос', icon: 'help' },
  { value: 'document', label: 'Документ', icon: 'doc' },
] as const

export function Workspace({ account, signedOut, themeToggle, example }: {
  account: Account; example?: Example; signedOut: () => void; themeToggle: ReactNode
}) {
  const storageKey = 'volgaask.management.' + account.id
  const [savedPage, setPage] = useSessionState<Page>(storageKey + '.page', 'chat')
  const [applications, setApplications] = useState<PendingApplication[]>([])
  const previousPage = useRef<Page>('chat')
  const page = savedPage === 'profile' ? 'profile'
    : (savedPage === 'kb' || savedPage === 'applications') && account.role !== 'Student' ? savedPage
    : savedPage === 'accounts' && account.role === 'Admin' ? 'accounts' : 'chat'
  const [chats, setChats] = useState<Chat[]>([])
  const [deleteTarget, setDeleteTarget] = useState<Chat | null>(null)
  const deleteDialog = useRef<HTMLDialogElement>(null)
  const [id, setId] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const [draft, setDraft] = useState<string>(example?.text ?? '')
  const [mode, setMode] = useState<string>(example?.mode ?? 'auto')
  const [revision, setRevision] = useState<Turn | null>(null)
  const composer = useRef<HTMLTextAreaElement>(null)
  const conversation = useRef<HTMLElement>(null)
  const [streams, setStreams] = useState<Record<string, { turn: Turn; status: string }>>({})
  const pending = streams[id]?.turn
  const status = streams[id]?.status
  const [error, setError] = useState('')
  const [loading, setBusy] = useState(false)
  const busy = loading || !!pending
  const welcome = !turns.length && !pending && !loading
  const active = useRef(new Map<string, AbortController>())
  const selected = useRef('')
  const historyVersion = useRef(0)
  const refresh = () => api<Chat[]>('chats').then(setChats)
  useEffect(() => {
    refresh().catch(e => setError(e.message))
    return () => { for (const controller of active.current.values()) controller.abort() }
  }, [])
  useEffect(() => {
    const view = conversation.current
    if (view) view.scrollTop = view.scrollHeight
  }, [turns, pending, page])
  useEffect(() => {
    if (deleteTarget && !deleteDialog.current?.open) deleteDialog.current?.showModal()
  }, [deleteTarget])

  async function open(chatId: string) {
    const version = ++historyVersion.current
    selected.current = chatId
    setId(chatId); setTurns([]); setPage('chat'); setDraft('')
    setRevision(null); setMode('auto')
    setBusy(true)
    setError('')
    try {
      const history = chatId ? await api<Turn[]>(`chats/${chatId}/messages`) : []
      if (version !== historyVersion.current) return
      setTurns(history)
    } catch (e) { if (version === historyVersion.current) setError((e as Error).message) }
    finally { if (version === historyVersion.current) setBusy(false) }
  }

  async function removeChat(chat: Chat) {
    if (busy) return
    deleteDialog.current?.close()
    setBusy(true)
    setError('')
    try {
      await api(`chats/${chat.id}`, { method: 'DELETE' })
      setChats(current => current.filter(item => item.id !== chat.id))
      if (id === chat.id) {
        selected.current = ''
        setId('')
        setTurns([])
        setDraft('')
        setRevision(null); setMode('auto')
      }
      setPage('chat')
    } catch (e) {
      setPage('chat')
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function send(question: string, choice?: IntentChoice, messageMode = mode) {
    if (!question || busy || active.current.has(id)) return
    let chatId = id
    setError('')
    if (!choice) setDraft('')
    const controller = new AbortController()
    let answer = ''
    let progress = ''
    function update() {
      const entry = { turn: { question, answer }, status: progress }
      setStreams(current => ({ ...current, [chatId]: entry }))
    }
    try {
      if (!chatId) {
        setBusy(true)
        const chat = await api<Chat>('chats', post())
        chatId = chat.id
        selected.current = chatId
        setChats(current => [chat, ...current]); setId(chatId); setBusy(false)
      }
      active.current.set(chatId, controller)
      update()
      const input = choice ? { question, mode: 'auto', choice } : { question, mode: messageMode, reviseFile: revision?.fileId }
      await stream(chatId, input, token => {
        answer += token; update()
      }, text => { progress = text; update() }, controller.signal)
      const history = await api<Turn[]>(`chats/${chatId}/messages`)
      if (selected.current !== chatId) return
      ++historyVersion.current
      setBusy(false); setTurns(history)
      setRevision(null); setMode('auto')
    } catch (e) {
      if (selected.current !== chatId || controller.signal.aborted) return
      setError((e as Error).message)
      if (choice && chatId) { void open(chatId); return }
      if (!chatId) setBusy(false)
      if (!choice) setDraft(question)
    }
    finally {
      active.current.delete(chatId)
      setStreams(current => { const next = { ...current }; delete next[chatId]; return next })
      if (!controller.signal.aborted) await refresh().catch(() => {})
    }
  }

  return <div className="shell">
    <WorkspaceNavigation account={account} themeToggle={themeToggle}
      signOut={() => api('auth/logout', post()).then(signedOut).catch(e => setError(e.message))}
      page={page} navigate={target => {
        if (target === 'profile' && page !== 'profile') previousPage.current = page
        setPage(target)
      }} selectedId={id} chats={chats} loading={loading} busy={busy}
      streaming={chatId => !!streams[chatId]} openChat={open} confirmDelete={setDeleteTarget} />
    <div className="layout">
      {page === 'profile' ? <ProfilePage account={account} back={() => setPage(previousPage.current)} /> :
        page === 'kb' ? <DocumentManagement storageKey={storageKey} /> :
        page === 'applications' ? <DocumentRecognition pending={applications} setPending={setApplications} /> :
        page === 'accounts' ? <Management account={account} /> :
        <main className={welcome ? 'chat start' : 'chat'}>
        {welcome ? <Greeting name={account.name} /> : <section className="conversation" ref={conversation}>
          <div className="thread">{[...turns, ...(pending ? [pending] : [])].map((t, i) =>
          <article key={i}><div className="question">{t.question}</div><div className="answer">
            {t.answer && <MarkdownText text={t.answer} />}
            {!!t.id && !!t.sources?.length && <AnswerSources key={id} chatId={id} turnId={t.id} sources={t.sources} />}
            {t.awaitingConfirmation && i === turns.length - 1 && !pending && !revision &&
              <div className="actions intent-choices">
                <button type="button" disabled={busy} onClick={() => send('Подтверждаю', undefined, 'confirm')}>
                  Подтвердить и создать документ
                </button>
              </div>}
            {!!t.options?.length && i === turns.length - 1 && !pending && !revision &&
              <div className="actions intent-choices" role="group" aria-label="Варианты ответа">
                {t.options.map(option => <button key={option} type="button" disabled={busy}
                  onClick={() => send(option, undefined, 'select')}>{option}</button>)}
              </div>}
            {t.awaitingIntent && i === turns.length - 1 && !pending &&
              <div className="actions intent-choices" role="group" aria-label="Уточнение сценария">
                <button type="button" disabled={busy} onClick={() => send('Оформить документ', 'document')}>Оформить документ</button>
                <button type="button" disabled={busy} onClick={() => send('Получить справочный ответ', 'question')}>Получить справочный ответ</button>
              </div>}
            {t === pending && <div className="loading" role="status">
              <span className="answer-wave" aria-hidden="true">
                <span /><span /><span /><span /><span />
              </span>
              {status || (t.answer ? 'Продолжаю ответ…' : 'Думаю…')}
            </div>}
            {t.fileId && <DocumentCard key={t.fileId} chatId={id} turn={t} busy={busy} revise={() => {
              setRevision(t); setMode('document'); composer.current?.focus()
            }} />}
          </div></article>)}</div></section>}
        <div className="compose-area"><div className="compose">{error && <p role="alert">{error}</p>}
          <form onSubmit={e => { e.preventDefault(); void send(draft.trim()) }}>
            {revision && <small>Доработка · {revision.documentTitle}</small>}
            <textarea ref={composer} aria-label="Сообщение" value={draft} maxLength={4000}
            placeholder={revision ? 'Что нужно исправить в документе?' : welcome ? 'Например, как получить социальную стипендию?' : 'Напишите сообщение…'} rows={2}
            onChange={e => setDraft(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); e.currentTarget.form?.requestSubmit() } }} />
            <div className="compose-controls">
              <div className="mode-buttons" role="group" aria-label="Режим сообщения">
                {modes.map(({ value, label, icon }) => <button type="button" key={value} disabled={busy}
                  title={label} aria-label={label} aria-pressed={mode === value}
                  onClick={() => { setMode(value); setRevision(null); composer.current?.focus() }}><Icon name={icon} />{mode === value && label}</button>)}
              </div>
              <button className="send" disabled={busy || !draft.trim()} aria-label="Отправить сообщение">
                <span>Отправить</span><Icon name="arrow" />
              </button>
            </div>
          </form></div></div>
        {welcome && <Suggestions choose={suggestion => {
          setDraft(suggestion.text)
          setMode(suggestion.mode)
          composer.current?.focus()
        }} />}
        </main>}
    </div>
    <dialog className="delete-dialog" ref={deleteDialog} aria-labelledby="delete-chat-title"
      aria-describedby="delete-chat-description" onClose={() => setDeleteTarget(null)}>
      <h2 id="delete-chat-title">Удалить чат?</h2>
      <p id="delete-chat-description">«{deleteTarget?.title}» исчезнет из истории.</p>
      <form method="dialog" className="actions">
        <button autoFocus>Отмена</button>
        <button type="button" className="danger" disabled={busy}
          onClick={() => { if (deleteTarget) void removeChat(deleteTarget) }}>Удалить</button>
      </form>
    </dialog>
  </div>
}

function AnswerSources({ chatId, turnId, sources }: { chatId: string; turnId: number; sources: ChatSource[] }) {
  const base = `/api/chats/${chatId}/files/sources/${turnId}`
  return <details className="answer-sources">
    <summary><Icon name="doc" />Источники · {sources.length}<Icon name="next" /></summary>
    <ul>
      {sources.map(({ documentId, title, pages }, index) => {
        const pdf = documentId && `${base}/${documentId}`
        return <li key={documentId ?? index}>
          {pdf ? <a href={pdf} target="_blank" rel="noopener noreferrer">{title}</a> : title}
          {!!pages.length && <span>стр. {pdf ? pages.map(page =>
            <a key={page} href={`${pdf}#page=${page}`} target="_blank" rel="noopener noreferrer"
              aria-label={`${title}, страница ${page}, открыть PDF в новой вкладке`}>{page}</a>
          ) : pages.join(', ')}</span>}
        </li>
      })}
    </ul>
  </details>
}
