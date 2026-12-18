import { lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react'
import { api, post, type Account, type Chat } from '../shared/api'
import { WorkspaceNavigation, type Page } from './WorkspaceNavigation'
import { useSessionState } from '../shared/sessionState'
import { ChatPage } from '../chat/ChatPage'
import { useChatSession } from '../chat/useChatSession'
import type { Example } from '../chat/ChatWelcome'
import type { PendingApplication } from '../recognition/recognitionTypes'

const ProfilePage = lazy(() => import('../accounts/Profile'))
const AccountManagement = lazy(() => import('../accounts/AccountManagement'))
const DocumentManagement = lazy(() => import('../documents/DocumentManagement'))
const DocumentRecognition = lazy(() => import('../recognition/DocumentRecognition'))

type WorkspaceProps = {
  account: Account
  example?: Example
  signedOut: () => void
  themeToggle: ReactNode
}

function allowedPage(page: Page, account: Account): Page {
  if (page === 'profile') return page
  if (page === 'accounts' && account.role === 'Admin') return page
  if ((page === 'kb' || page === 'applications') && account.role !== 'Student') return page
  return 'chat'
}

export default function Workspace({ account, signedOut, themeToggle, example }: WorkspaceProps) {
  const storageKey = 'volgaask.management.' + account.id
  const [savedPage, setPage] = useSessionState<Page>(storageKey + '.page', 'chat')
  const page = allowedPage(savedPage, account)
  const previousPage = useRef<Page>('chat')
  const [applications, setApplications] = useState<PendingApplication[]>([])
  const [deleteTarget, setDeleteTarget] = useState<Chat | null>(null)
  const [logoutError, setLogoutError] = useState('')
  const session = useChatSession(example, () => setPage('chat'))

  function navigate(target: Page) {
    if (target === 'profile' && page !== 'profile') previousPage.current = page
    setPage(target)
  }

  function renderPage() {
    switch (page) {
      case 'profile': return <ProfilePage account={account} back={() => setPage(previousPage.current)} />
      case 'kb': return <DocumentManagement storageKey={storageKey} />
      case 'applications': return <DocumentRecognition pending={applications} setPending={setApplications} />
      case 'accounts': return <AccountManagement account={account} />
      default: return <ChatPage session={session} name={account.name} />
    }
  }

  return <div className="shell">
    <WorkspaceNavigation account={account} themeToggle={themeToggle}
      signOut={() => api('auth/logout', post()).then(signedOut).catch(error => setLogoutError(error.message))}
      page={page} navigate={navigate} selectedId={session.history.id} chatList={session.chatList}
      loading={session.loading} busy={session.busy} streaming={session.streaming}
      openChat={session.open} confirmDelete={setDeleteTarget} />
    <div className="layout">
      {logoutError && <p role="alert">{logoutError}</p>}
      <Suspense fallback={<main className="management" role="status">Загрузка…</main>}>{renderPage()}</Suspense>
    </div>
    {deleteTarget && <DeleteChatDialog chat={deleteTarget} busy={session.busy}
      close={() => setDeleteTarget(null)} remove={session.removeChat} />}
  </div>
}

function DeleteChatDialog({ chat, busy, close, remove }: {
  chat: Chat; busy: boolean; close: () => void; remove: (chat: Chat) => Promise<void>
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => { dialog.current?.showModal() }, [])
  return <dialog className="delete-dialog" ref={dialog} aria-labelledby="delete-chat-title"
    aria-describedby="delete-chat-description" onClose={close}>
    <h2 id="delete-chat-title">Удалить чат?</h2>
    <p id="delete-chat-description">«{chat.title}» исчезнет из истории.</p>
    <form method="dialog" className="actions">
      <button autoFocus>Отмена</button>
      <button type="submit" className="danger" disabled={busy} onClick={() => void remove(chat)}>Удалить</button>
    </form>
  </dialog>
}
