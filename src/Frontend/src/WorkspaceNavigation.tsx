import { useId, useRef, useState, type ReactNode } from 'react'
import { roles, type Account, type Chat } from './api'
import { Brand } from './Brand'
import { WorkspaceIcon as Icon } from './WorkspaceIcon'

export type Page = 'chat' | 'kb' | 'applications' | 'accounts'

type NavigationProps = {
  account: Account | null
  themeToggle: ReactNode
  page: Page
  navigate: (page: Page) => void
  chats: Chat[]
  selectedId: string
  loading: boolean
  busy: boolean
  streaming: (id: string) => boolean
  openChat: (id: string) => void
  confirmDelete: (chat: Chat) => void
  signIn: () => void
  signOut: () => void
}

const SWIPE_DISTANCE = 32

export function WorkspaceNavigation(props: NavigationProps) {
  const { account, themeToggle, page, chats, loading, busy } = props
  const drawer = useRef<HTMLDialogElement>(null)
  const swipe = useRef<{ x: number; y: number } | null>(null)
  const [query, setQuery] = useState('')
  const search = query.trim().toLocaleLowerCase('ru')
  const visible = search ? chats.filter(chat => chat.title.toLocaleLowerCase('ru').includes(search)) : chats
  const staff = account && account.role !== 'User'
  const initial = account && Array.from(account.name)[0]?.toUpperCase()

  function navigate(target: Page) {
    drawer.current?.close()
    props.navigate(target)
  }

  function openChat(id: string) {
    drawer.current?.close()
    props.openChat(id)
  }

  function showHistory() {
    setQuery('')
    drawer.current?.showModal()
  }

  return <>
    {account ? <button className="menu workspace-menu" aria-label="История и меню" title="История и меню"
      aria-haspopup="dialog" onClick={showHistory}><Icon name="menu" /></button> :
      <div className="guest-controls">
        <SettingsButton>{themeToggle}</SettingsButton>
        <button className="guest-sign-in" onClick={props.signIn}>Войти в аккаунт</button>
      </div>}
    {account && <dialog ref={drawer} className="history-drawer" aria-label="История чатов"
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
        <h2 className="chats-heading">Чаты</h2>
        <div className="history-search">
          <Icon name="search" />
          <input type="search" placeholder="Поиск по чатам" aria-label="Поиск по чатам"
            value={query} onChange={event => setQuery(event.target.value)} />
        </div>
        <nav aria-label="История чатов">
          {!visible.length && <p role="status">{search ? 'Чаты не найдены' : 'Здесь появятся ваши чаты'}</p>}
          {visible.map(chat => <div className="history-item" key={chat.id}>
            <button disabled={loading} aria-current={page === 'chat' && chat.id === props.selectedId ? 'page' : undefined}
              title={chat.title} onClick={() => openChat(chat.id)}>
              <Icon name="chat" /><span>{chat.title}</span>
            </button>
            <button className="delete-chat" disabled={busy || props.streaming(chat.id)} title="Удалить чат"
              aria-label={`Удалить чат «${chat.title}»`} onClick={() => props.confirmDelete(chat)}><Icon name="close" /></button>
          </div>)}
        </nav>
        {staff && <div className="service-links">
          <button onClick={() => navigate('applications')}><Icon name="scan" />Обработка заявлений</button>
          <button aria-current={page === 'kb' ? 'page' : undefined} disabled={busy} onClick={() => navigate('kb')}><Icon name="folder" />Управление документами</button>
          {account.role === 'Admin' && <button disabled={busy} onClick={() => navigate('accounts')}><Icon name="users" />Пользователи</button>}
        </div>}
        <div className="profile">
          <span className="avatar" aria-hidden="true">{initial}</span>
          <div>{account.name}<small>{roles[account.role]}</small></div>
          <SettingsButton>{themeToggle}</SettingsButton>
          <button aria-label="Выйти" title="Выйти" onClick={props.signOut}><Icon name="logout" /></button>
        </div>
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
    </dialog>}
  </>
}

export function SettingsButton({ children }: { children: ReactNode }) {
  const popoverId = useId()
  const popover = useRef<HTMLElement>(null)

  function positionMenu(button: HTMLButtonElement) {
    const menu = popover.current
    if (!menu) return
    const bounds = button.getBoundingClientRect()
    menu.style.setProperty('--button-right', bounds.right + 'px')
    menu.style.setProperty('--button-bottom', bounds.bottom + 'px')
    menu.style.setProperty('--button-top', bounds.top + 'px')
  }

  return <>
    <button type="button" className="settings-button" aria-label="Настройки" title="Настройки"
      popoverTarget={popoverId} onClick={event => positionMenu(event.currentTarget)}><Icon name="settings" /></button>
    <section ref={popover} className="settings-popover" id={popoverId} popover="auto" aria-label="Настройки">
      {children}
    </section>
  </>
}
