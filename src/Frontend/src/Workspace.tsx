import { useEffect, useRef, useState, type ReactNode } from 'react'
import { api, post, stream, type Account, type Chat, type IntentChoice, type Turn } from './api'
import { WorkspaceNavigation, type Page } from './WorkspaceNavigation'
import { WorkspaceIcon as Icon } from './WorkspaceIcon'
import university from './assets/volgatech.jpg'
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

const suggestions = [
  { mode: 'document', text: 'Хочу оформить заявление на материальную помощь' },
  { mode: 'question', text: 'Как рассчитывается оценка по системе РИТМ?' },
  { mode: 'question', text: 'Где заказать справку о месте обучения?' },
] as const

export function Workspace({ account, signedOut, signIn, themeToggle }: {
  account: Account | null; signedOut: () => void; signIn: () => void; themeToggle: ReactNode
}) {
  const storageKey = 'volgaask.management.' + (account?.id ?? 'guest')
  const [savedPage, setPage] = useSessionState<Page>(storageKey + '.page', 'chat')
  const [applications, setApplications] = useState<PendingApplication[]>([])
  const page = (savedPage === 'kb' || savedPage === 'applications') && account && account.role !== 'User' ? savedPage
    : savedPage === 'accounts' && account?.role === 'Admin' ? 'accounts' : 'chat'
  const [chats, setChats] = useState<Chat[]>([])
  const [deleteTarget, setDeleteTarget] = useState<Chat | null>(null)
  const deleteDialog = useRef<HTMLDialogElement>(null)
  const [id, setId] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const [draft, setDraft] = useState('')
  const [mode, setMode] = useState('auto')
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
    if (account) refresh().catch(e => setError(e.message))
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

  async function send(question: string, choice?: IntentChoice) {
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
      if (account && !chatId) {
        setBusy(true)
        const chat = await api<Chat>('chats', post())
        chatId = chat.id
        selected.current = chatId
        setChats(current => [chat, ...current]); setId(chatId); setBusy(false)
      }
      active.current.set(chatId, controller)
      update()
      const input = choice ? { question, mode: 'auto', choice } : { question, mode, reviseFile: revision?.fileId }
      await stream(account ? chatId : null, account ? input : { question }, token => {
        answer += token; update()
      }, text => { progress = text; update() }, controller.signal)
      if (account) {
        const history = await api<Turn[]>(`chats/${chatId}/messages`)
        if (selected.current !== chatId) return
        ++historyVersion.current
        setBusy(false); setTurns(history)
      } else setTurns(current => [...current, { question, answer }])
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
      if (account && !controller.signal.aborted) await refresh().catch(() => {})
    }
  }

  return <div className="shell">
    <WorkspaceNavigation account={account} themeToggle={themeToggle} signIn={signIn}
      signOut={() => api('auth/logout', post()).then(signedOut).catch(e => setError(e.message))}
      page={page} navigate={setPage} selectedId={id} chats={chats} loading={loading} busy={busy}
      streaming={chatId => !!streams[chatId]} openChat={open} confirmDelete={setDeleteTarget} />
    <div className="layout">
      {page === 'kb' ? <DocumentManagement storageKey={storageKey} /> :
        page === 'applications' ? <DocumentRecognition pending={applications} setPending={setApplications} /> :
        page === 'accounts' && account ? <Management account={account} /> :
        <main className={welcome ? 'chat start' : 'chat'}>
        {welcome ? <div className="greeting">
          <div>
            <h1>{account ? <>Привет, <em>{account.name}!</em></> : <>Привет! Я <em>VolgaAsk</em></>}</h1>
            <p>Что хотите узнать или оформить в Волгатехе?</p>
          </div>
          <div className="campus"><img src={university} alt="Волгатех" /></div>
        </div> : <section className="conversation" ref={conversation}>
          <div className="thread">{[...turns, ...(pending ? [pending] : [])].map((t, i) =>
          <article key={i}><div className="question">{t.question}</div><div className="answer">
            {t.answer && <MarkdownText text={t.answer} />}
            {t.awaitingIntent && i === turns.length - 1 && !pending &&
              <div className="actions intent-choices" role="group" aria-label="Уточнение сценария">
                <button type="button" disabled={busy} onClick={() => send('Оформить документ', 'document')}>Оформить документ</button>
                <button type="button" disabled={busy} onClick={() => send('Получить справочный ответ', 'question')}>Получить справочный ответ</button>
              </div>}
            {t === pending && <div className="loading" role="status">
              <span className="spinner" aria-hidden="true" />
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
                {account ? modes.map(({ value, label, icon }) => <button type="button" key={value} disabled={busy}
                  title={label} aria-label={label} aria-pressed={mode === value}
                  onClick={() => { setMode(value); setRevision(null); composer.current?.focus() }}><Icon name={icon} />{mode === value && label}</button>)
                  : <small>Гость · история не сохраняется</small>}
              </div>
              <button className="send" disabled={busy || !draft.trim()} aria-label="Отправить сообщение">
                <span>Отправить</span><Icon name="arrow" />
              </button>
            </div>
          </form></div></div>
        {welcome && <section className="suggestions">
          <h2>С чего начать</h2>
          {suggestions.map(example => {
            const requiresLogin = !account && example.mode === 'document'
            return <button key={example.text} onClick={() => {
              if (requiresLogin) return signIn()
              setDraft(example.text)
              setMode(example.mode)
              composer.current?.focus()
            }}>
              <Icon name={example.mode === 'document' ? 'doc' : 'help'} />
              <span>{example.text}{requiresLogin && <small>Требуется аккаунт</small>}</span>
              <Icon name="arrow" />
            </button>
          })}
        </section>}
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
