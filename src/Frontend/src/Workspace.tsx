import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { api, post, roles, stream, type Account, type Chat, type IntentChoice, type Turn } from './api'
import { Brand } from './Brand'
import { Management } from './Management'
import { DocumentManagement } from './DocumentManagement'
import { DocumentRecognition, type PendingApplication } from './DocumentRecognition'
import { DocumentCard } from './DocumentCard'
import { MarkdownText } from './MarkdownText'
import { useSessionState } from './sessionState'
import questionIcon from './assets/baffled.png'
import documentIcon from './assets/ai-document.png'
import managementIcon from './assets/management.png'
import logoutIcon from './assets/quit.png'

const modes = [
  { value: 'auto', label: 'Автоматически', icon: '✦' },
  { value: 'question', label: 'Вопрос об университете', icon: '?' },
  { value: 'document', label: 'Оформление документа', icon: <span className="compose-document-icon" aria-hidden="true" /> },
]

export function Workspace({ account, signedOut, signIn, themeToggle }: {
  account: Account | null; signedOut: () => void; signIn: () => void; themeToggle: ReactNode
}) {
  const [sidebar, setSidebar] = useState(false)
  const sidebarDrag = useRef<{ pointerId: number; x: number; y: number } | null>(null)
  const storageKey = 'volgaask.management.' + (account?.id ?? 'guest')
  const [savedPage, setPage] = useSessionState<'chat' | 'accounts' | 'kb' | 'applications'>(storageKey + '.page', 'chat')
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
  const composeArea = useRef<HTMLDivElement>(null)
  const [streams, setStreams] = useState<Record<string, { turn: Turn; status: string }>>({})
  const pending = streams[id]?.turn
  const status = streams[id]?.status
  const [error, setError] = useState('')
  const [loading, setBusy] = useState(false)
  const busy = loading || !!pending
  const end = useRef<HTMLDivElement>(null)
  const active = useRef(new Map<string, AbortController>())
  const selected = useRef('')
  const historyVersion = useRef(0)
  const refresh = () => api<Chat[]>('chats').then(setChats)
  useEffect(() => {
    if (account) refresh().catch(e => setError(e.message))
    return () => { for (const controller of active.current.values()) controller.abort() }
  }, [])
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [turns, pending])
  useLayoutEffect(() => {
    const area = composeArea.current
    const chat = area?.parentElement
    if (!area || !chat) return
    const measure = () => chat.style.setProperty('--compose-height', `${area.offsetHeight}px`)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(area)
    return () => observer.disconnect()
  }, [page])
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
      if (window.innerWidth < 760) setSidebar(false)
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

  return <div className={account ? 'shell' : 'shell guest-shell'}><header>
    {account && <button className="menu" aria-label="Боковая панель" aria-expanded={sidebar} onClick={() => setSidebar(!sidebar)}>☰</button>}
    <Brand showEmblem />
    <div className="header-user-controls">
      {account ? <div className="profile">
        <div className="profile-user"><span className="avatar" aria-hidden="true">{Array.from(account.name)[0]?.toUpperCase()}</span>
          <span>{account.name}<small>{roles[account.role]}</small></span></div>
        <button className="logout-button" aria-label="Выйти" title="Выйти"
          onClick={() => api('auth/logout', post()).then(signedOut).catch(e => setError(e.message))}>
          <span className="accent-icon logout-icon" style={{ maskImage: `url(${logoutIcon})` }} aria-hidden="true" />
        </button>
      </div> : <button className="guest-sign-in" type="button" onClick={signIn}>Войти в аккаунт</button>}
      {themeToggle}
    </div></header>
    <div className="layout">{account && sidebar && <aside><button className="new" disabled={loading} onClick={() => open('')}>＋ Новый чат</button>
      {account.role !== 'User' && <div className="workspace-links"><h2>Рабочее пространство</h2>
        <button aria-current={page === 'chat' ? 'page' : undefined} onClick={() => setPage('chat')}>Чаты</button>
        <button aria-current={page === 'applications' ? 'page' : undefined} onClick={() => {
          setPage('applications'); if (window.innerWidth < 760) setSidebar(false)
        }}>Обработка заявлений</button>
      </div>}
      {page === 'chat' && <><h2>История</h2><nav>{chats.map(c => <div className="history-item" key={c.id}>
        <button disabled={loading} className={id === c.id ? 'selected' : ''} onClick={() => open(c.id)}>{c.title}</button>
        <button className="delete-chat" disabled={busy || !!streams[c.id]} aria-label={`Удалить чат «${c.title}»`}
          title="Удалить чат" onClick={() => setDeleteTarget(c)}>×</button>
      </div>)}</nav></>}
      <div className="tools">
        {page !== 'chat' && <h2>Управление</h2>}
        {account.role !== 'User' && <button className="management-link" disabled={busy}
          onClick={() => {setPage('kb'); setSidebar(false)}}>
          <span className="accent-icon management-icon" style={{ maskImage: `url(${managementIcon})` }} aria-hidden="true" />
          Управление документами
        </button>}
        {account.role === 'Admin' && <button disabled={busy} onClick={() => {setPage('accounts'); setSidebar(false)}}>Пользователи</button>}</div>
      <div className="sidebar-handle" aria-hidden="true"
        onPointerDown={event => {
          if (!event.isPrimary || event.button !== 0) return
          event.currentTarget.setPointerCapture(event.pointerId)
          sidebarDrag.current = { pointerId: event.pointerId, x: event.clientX, y: event.clientY }
        }}
        onPointerMove={event => {
          const start = sidebarDrag.current
          if (start?.pointerId !== event.pointerId) return
          const left = start.x - event.clientX
          const vertical = Math.abs(start.y - event.clientY)
          if (left >= 32 && left > vertical) {
            sidebarDrag.current = null
            setSidebar(false)
          }
        }}
        onLostPointerCapture={event => {
          if (sidebarDrag.current?.pointerId === event.pointerId) sidebarDrag.current = null
        }} /></aside>}
      {page === 'kb' ? <DocumentManagement storageKey={storageKey} back={() => setPage('chat')} /> :
        page === 'applications' ? <DocumentRecognition pending={applications} setPending={setApplications}
          onWorkspaceClick={() => setSidebar(false)} /> :
        page === 'accounts' && account ? <Management account={account} back={() => setPage('chat')} /> :
        <main className="chat" onClick={sidebar ? () => setSidebar(false) : undefined}><section className="conversation">
        {!turns.length && !pending ? <div className="greeting"><Brand showEmblem />
          <h1>Чем могу помочь{account && <>, <em>{account.name}</em></>}?</h1>
          <div className="actions">{[
            { value: 'document', label: 'Создать документ', icon: documentIcon },
            { value: 'question', label: 'Задать вопрос', icon: questionIcon },
          ].map(({ value, label, icon }) =>
            <button key={value} className={!account && value === 'document' ? 'guest-document' : undefined}
              onClick={() => {
                if (!account && value === 'document') { signIn(); return }
                setMode(value); composer.current?.focus()
              }}>
              <span className="accent-icon greeting-action-icon" style={{ maskImage: `url(${icon})` }} aria-hidden="true" />{label}
              {!account && <small>{value === 'document' ? 'Требуется аккаунт' : 'Доступно без регистрации'}</small>}
            </button>)}</div></div> :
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
          </div></article>)}<div ref={end} /></div>}
        </section><div className="compose-area" ref={composeArea}><div className="compose">{error && <p role="alert">{error}</p>}
          <form onSubmit={e => { e.preventDefault(); void send(draft.trim()) }}>
            {revision && <small>Доработка · {revision.documentTitle}</small>}
            <textarea ref={composer} aria-label="Сообщение" value={draft} maxLength={4000}
            placeholder={revision ? 'Что нужно исправить в документе?' : 'Напишите сообщение…'} rows={2}
            onChange={e => setDraft(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); e.currentTarget.form?.requestSubmit() } }} />
            <div className="compose-controls">
              <div className="mode-buttons" role="group" aria-label="Режим сообщения">
                {account ? modes.map(({ value, label, icon }) => <button type="button" key={value} disabled={busy}
                  title={label} aria-label={label} aria-pressed={mode === value}
                  onClick={() => { setMode(value); setRevision(null); composer.current?.focus() }}>{icon}</button>)
                  : <small>Гость · история не сохраняется</small>}
              </div>
              <button className="send" disabled={busy || !draft.trim()} aria-label="Отправить сообщение" />
            </div>
          </form></div></div></main>}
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
