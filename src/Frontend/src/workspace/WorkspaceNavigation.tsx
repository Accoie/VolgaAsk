import { HistorySkeleton } from '../shared/Skeletons'
import { SettingsButton } from '../shared/SettingsButton'
import { useRef, type ReactNode } from 'react'
import { roles, type Account } from '../accounts/accountTypes'
import { type Chat } from '../chat/chatTypes'
import type { ChatList } from '../chat/useChatList'
import { Brand } from '../shared/Brand'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import { useChatPress } from './useChatPress'

export type WorkspacePage = 'chat' | 'kb' | 'applications' | 'accounts' | 'profile'

type WorkspaceNavigationProps = {
  account: Account
  themeToggle: ReactNode
  page: WorkspacePage
  onNavigate: (page: WorkspacePage) => void
  chatList: ChatList
  selectedId: string
  loading: boolean
  busy: boolean
  isStreaming: (id: string) => boolean
  onOpenChat: (id: string) => void
  onDeleteChat: (chat: Chat) => void
  onSignOut: () => void
}

const SWIPE_DISTANCE = 32

export function WorkspaceNavigation(props: WorkspaceNavigationProps) {
  const { page, chatList, loading } = props
  const historyDrawerRef = useRef<HTMLDialogElement>(null)

  function navigate(target: WorkspacePage) {
    historyDrawerRef.current?.close()
    props.onNavigate(target)
  }

  function openChat(id: string) {
    historyDrawerRef.current?.close()
    props.onOpenChat(id)
  }

  function showHistory() {
    chatList.setQuery('')
    historyDrawerRef.current?.showModal()
  }

  return (
    <>
      <ChatHistoryButton onShowHistory={showHistory} />
      <dialog
        ref={historyDrawerRef}
        className="history-drawer"
        aria-label="История чатов"
        onPointerDown={(event) => {
          if (event.target === event.currentTarget) historyDrawerRef.current?.close()
        }}
      >
        <aside>
          <DrawerHeading page={page} onNavigate={navigate} onClose={() => historyDrawerRef.current?.close()} />
          <button className="primary new-chat" disabled={loading} onClick={() => openChat('')}>
            <Icon name="plus" />
            Новый чат
          </button>
          <ChatHistoryList {...props} onOpenChat={openChat} />
          <NavigationFooter {...props} onNavigate={navigate} />
          <SwipeHandle onClose={() => historyDrawerRef.current?.close()} />
        </aside>
      </dialog>
    </>
  )
}

function ChatHistoryList(props: WorkspaceNavigationProps) {
  const { chatList } = props
  const { rows: visible, query } = chatList
  return (
    <>
      <h2 className="chats-heading">Чаты</h2>
      <ChatHistorySearch chatList={chatList} />
      <nav
        aria-label="История чатов"
        onScroll={(event) => {
          const list = event.currentTarget
          if (chatList.hasNextPage && list.scrollHeight - list.scrollTop <= list.clientHeight * 1.5)
            void chatList.next()
        }}
      >
        {chatList.error && <p role="alert">{chatList.error}</p>}
        {!chatList.loading && !chatList.error && !visible.length && (
          <p role="status">{query.trim() ? 'Чаты не найдены' : 'Здесь появятся ваши чаты'}</p>
        )}
        {chatList.loading && !visible.length && <HistorySkeleton />}
        {visible.map((chat) => (
          <ChatHistoryRow key={chat.id} {...props} chat={chat} />
        ))}
        {chatList.hasNextPage && (
          <button disabled={chatList.loading} onClick={() => void chatList.next()}>
            Показать ещё
          </button>
        )}
      </nav>
    </>
  )
}

function NavigationFooter(props: WorkspaceNavigationProps) {
  const { account, page, themeToggle, busy, onNavigate } = props
  const staff = account.role !== 'Student'
  const initial = account.name[0]?.toUpperCase()
  return (
    <>
      {staff && (
        <div className="service-links">
          <button onClick={() => onNavigate('applications')}>
            <Icon name="scan" />
            Обработка заявлений
          </button>
          <button aria-current={page === 'kb' ? 'page' : undefined} disabled={busy} onClick={() => onNavigate('kb')}>
            <Icon name="folder" />
            Управление документами
          </button>
          {account.role === 'Admin' && (
            <button disabled={busy} onClick={() => onNavigate('accounts')}>
              <Icon name="users" />
              Пользователи
            </button>
          )}
        </div>
      )}
      <div className="profile">
        <button className="profile-link" title="Мой профиль" onClick={() => onNavigate('profile')}>
          <span className="avatar" aria-hidden="true">
            {initial}
          </span>
          <span>
            {account.name}
            <small>{roles[account.role]}</small>
          </span>
        </button>
        <SettingsButton>{themeToggle}</SettingsButton>
        <button aria-label="Выйти" title="Выйти" onClick={props.onSignOut}>
          <Icon name="logout" />
        </button>
      </div>
    </>
  )
}

function SwipeHandle({ onClose }: { onClose: () => void }) {
  const swipeStartRef = useRef<{ x: number; y: number } | null>(null)
  return (
    <div
      className="sidebar-handle"
      aria-hidden="true"
      onPointerDown={(event) => {
        if (!event.isPrimary || event.button !== 0) return
        event.currentTarget.setPointerCapture(event.pointerId)
        swipeStartRef.current = { x: event.clientX, y: event.clientY }
      }}
      onPointerMove={(event) => {
        if (!swipeStartRef.current || !event.isPrimary) return
        const left = swipeStartRef.current.x - event.clientX
        if (left >= SWIPE_DISTANCE && left > Math.abs(swipeStartRef.current.y - event.clientY)) onClose()
      }}
      onLostPointerCapture={() => {
        swipeStartRef.current = null
      }}
    />
  )
}

function DrawerHeading({
  page,
  onNavigate,
  onClose,
}: Pick<WorkspaceNavigationProps, 'page' | 'onNavigate'> & { onClose: () => void }) {
  return (
    <div className="drawer-heading">
      {page === 'chat' ? (
        <Brand showEmblem />
      ) : (
        <button className="brand-link" aria-label="Открыть текущий чат" onClick={() => onNavigate('chat')}>
          <Brand showEmblem />
        </button>
      )}
      <button className="menu" aria-label="Закрыть историю" onClick={() => onClose()}>
        <Icon name="panel" />
      </button>
    </div>
  )
}

function ChatHistorySearch({ chatList }: { chatList: ChatList }) {
  const { query, setQuery } = chatList
  return (
    <div className="history-search">
      <Icon name="search" />
      <input
        type="search"
        placeholder="Поиск по чатам"
        aria-label="Поиск по чатам"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
      />
    </div>
  )
}

function ChatHistoryButton({ onShowHistory }: { onShowHistory: () => void }) {
  return (
    <button
      className="menu workspace-menu"
      aria-label="История и меню"
      title="История и меню"
      aria-haspopup="dialog"
      onClick={onShowHistory}
    >
      <Icon name="menu" />
    </button>
  )
}

function ChatHistoryRow(props: WorkspaceNavigationProps & { chat: Chat }) {
  const { page, loading, busy, onOpenChat, chat } = props
  const canDelete = !busy && !props.isStreaming(chat.id)
  const press = useChatPress(() => onOpenChat(chat.id), canDelete ? () => props.onDeleteChat(chat) : undefined)
  return (
    <div className="history-item">
      <button
        disabled={loading}
        aria-current={page === 'chat' && chat.id === props.selectedId ? 'page' : undefined}
        title={chat.title}
        {...press}
      >
        <Icon name="chat" />
        <span>{chat.title}</span>
      </button>
      <button
        className="delete-chat"
        disabled={!canDelete}
        title="Удалить чат"
        aria-label={`Удалить чат «${chat.title}»`}
        onClick={() => props.onDeleteChat(chat)}
      >
        <Icon name="close" />
      </button>
    </div>
  )
}
