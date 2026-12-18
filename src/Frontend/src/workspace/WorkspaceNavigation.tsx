import { SettingsButton } from '../shared/SettingsButton'
import { useRef, type ReactNode } from 'react'
import { roles, type Account, type Chat } from '../shared/api'
import type { ChatList } from '../chat/useChatList'
import { Brand } from '../shared/Brand'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'

export type Page = 'chat' | 'kb' | 'applications' | 'accounts' | 'profile'

type NavigationProps = {
  account: Account
  themeToggle: ReactNode
  page: Page
  navigate: (page: Page) => void
  chatList: ChatList
  selectedId: string
  loading: boolean
  busy: boolean
  streaming: (id: string) => boolean
  openChat: (id: string) => void
  confirmDelete: (chat: Chat) => void
  signOut: () => void
}

const SWIPE_DISTANCE = 32

export function WorkspaceNavigation(props: NavigationProps) {
  const { page, chatList, loading } = props
  const drawer = useRef<HTMLDialogElement>(null)
  const swipe = useRef<{ x: number; y: number } | null>(null)
  function navigate(target: Page) {
    drawer.current?.close()
    props.navigate(target)
  }

  function openChat(id: string) {
    drawer.current?.close()
    props.openChat(id)
  }

  function showHistory() {
    chatList.setQuery('')
    drawer.current?.showModal()
  }

  return <>
    <button className="menu workspace-menu" aria-label="История и меню" title="История и меню"
      aria-haspopup="dialog" onClick={showHistory}><Icon name="menu" /></button>
    <dialog ref={drawer} className="history-drawer" aria-label="История чатов"
      onClick={event => { if (event.target === event.currentTarget) drawer.current?.close() }}>
      <aside>
        <div className="drawer-heading">
          {page === 'chat' ? <Brand showEmblem /> :
            <button className="brand-link" aria-label="Открыть текущий чат" onClick={() => navigate('chat')}>
              <Brand showEmblem />
            </button>}
          <button className="menu" aria-label="Закрыть историю" onClick={() => drawer.current?.close()}><Icon name="panel" /></button>
        </div>
        <button className="primary new-chat" disabled={loading} onClick={() => openChat('')}><Icon name="plus" />Новый чат</button>
        <HistoryList {...props} openChat={openChat} />
        <NavigationFooter {...props} navigate={navigate} />
        <div className="sidebar-handle" aria-hidden="true" onPointerDown={event => {
          if (!event.isPrimary || event.button !== 0) return
          event.currentTarget.setPointerCapture(event.pointerId)
          swipe.current = { x: event.clientX, y: event.clientY }
        }} onPointerMove={event => {
          if (!swipe.current || !event.isPrimary) return
          const left = swipe.current.x - event.clientX
          if (left >= SWIPE_DISTANCE && left > Math.abs(swipe.current.y - event.clientY)) drawer.current?.close()
        }} onLostPointerCapture={() => { swipe.current = null }} />
      </aside>
    </dialog>
  </>
}

function HistoryList(props: NavigationProps) {
  const { page, loading, busy, chatList, openChat } = props
  const { rows: visible, query, setQuery } = chatList
  return <>
    <h2 className="chats-heading">Чаты</h2>
    <div className="history-search">
      <Icon name="search" />
      <input type="search" placeholder="Поиск по чатам" aria-label="Поиск по чатам"
        value={query} onChange={event => setQuery(event.target.value)} />
    </div>
    <nav aria-label="История чатов" onScroll={event => {
      const list = event.currentTarget
      if (chatList.more && list.scrollHeight - list.scrollTop <= list.clientHeight * 1.5) void chatList.next()
    }}>
      {chatList.error && <p role="alert">{chatList.error}</p>}
      {!chatList.loading && !chatList.error && !visible.length && <p role="status">{query.trim() ? 'Чаты не найдены' : 'Здесь появятся ваши чаты'}</p>}
      {visible.map(chat => <div className="history-item" key={chat.id}>
        <button disabled={loading} aria-current={page === 'chat' && chat.id === props.selectedId ? 'page' : undefined}
          title={chat.title} onClick={() => openChat(chat.id)}>
          <Icon name="chat" /><span>{chat.title}</span>
        </button>
        <button className="delete-chat" disabled={busy || props.streaming(chat.id)} title="Удалить чат"
          aria-label={`Удалить чат «${chat.title}»`} onClick={() => props.confirmDelete(chat)}><Icon name="close" /></button>
      </div>)}
      {chatList.more && <button disabled={chatList.loading} onClick={() => void chatList.next()}>Показать ещё</button>}
    </nav>
  </>
}

function NavigationFooter(props: NavigationProps) {
  const { account, page, themeToggle, busy, navigate } = props
  const staff = account.role !== 'Student'
  const initial = account.name[0]?.toUpperCase()
  return <>
    {staff && <div className="service-links">
      <button onClick={() => navigate('applications')}><Icon name="scan" />Обработка заявлений</button>
      <button aria-current={page === 'kb' ? 'page' : undefined} disabled={busy} onClick={() => navigate('kb')}><Icon name="folder" />Управление документами</button>
      {account.role === 'Admin' && <button disabled={busy} onClick={() => navigate('accounts')}><Icon name="users" />Пользователи</button>}
    </div>}
    <div className="profile">
      <button className="profile-link" title="Мой профиль" onClick={() => navigate('profile')}>
        <span className="avatar" aria-hidden="true">{initial}</span>
        <span>{account.name}<small>{roles[account.role]}</small></span>
      </button>
      <SettingsButton>{themeToggle}</SettingsButton>
      <button aria-label="Выйти" title="Выйти" onClick={props.signOut}><Icon name="logout" /></button>
    </div>
  </>
}
