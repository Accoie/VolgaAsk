import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api, post, roles, type Account, type Role } from './api'
import { WorkspaceIcon as Icon } from './WorkspaceIcon'

const filters = { all: 'Все', Student: 'Студенты', Employee: 'Сотрудники', Admin: 'Администраторы' }
type Filter = keyof typeof filters
const options = Object.entries(roles).map(([role, name]) => <option value={role} key={role}>{name}</option>)

export function Management({ account }: { account: Account }) {
  const [accounts, setAccounts] = useState<Account[]>([])
  const [filter, setFilter] = useState<Filter>('all')
  const [status, setStatus] = useState('all')
  const [search, setSearch] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [creating, setCreating] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    api<Account[]>('accounts', { signal: controller.signal }).then(setAccounts)
      .catch(e => { if (!controller.signal.aborted) setError(e.message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [])

  async function update(user: Account, changes: { role: Role } | { isActive: boolean }) {
    const setting = 'role' in changes ? 'role' : 'access'
    setBusy(true)
    setError('')
    try {
      await api(`accounts/${user.id}/${setting}`, { ...post(changes), method: 'PUT' })
      setAccounts(list => list.map(a => a.id === user.id ? { ...a, ...changes } : a))
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }

  function created(user: Account) {
    setAccounts(list => [...list, user].sort((a, b) => a.login.localeCompare(b.login)))
    setFilter('all')
    setStatus('all')
    setSearch('')
    setCreating(false)
  }

  const query = search.trim().toLocaleLowerCase('ru')
  const visible = accounts.filter(user =>
    (filter === 'all' || user.role === filter) &&
    (status === 'all' || user.isActive === (status === 'active')) &&
    (user.name + ' ' + user.login).toLocaleLowerCase('ru').includes(query))

  return <main className="management people-page accounts">
    <header>
      <h1>Пользователи</h1>
      <button className="primary" disabled={busy || loading} onClick={() => setCreating(true)}>
        <Icon name="plus" />Создать аккаунт
      </button>
    </header>
    <div className="role-filters" role="group" aria-label="Фильтр по роли">
      {(Object.keys(filters) as Filter[]).map(key =>
        <button key={key} aria-pressed={filter === key} onClick={() => setFilter(key)}>
          {filters[key]}<span>{key === 'all' ? accounts.length : accounts.filter(a => a.role === key).length}</span>
        </button>)}
    </div>
    <div className="account-tools">
      <label><Icon name="search" />
        <input type="search" aria-label="Поиск по имени или логину" placeholder="Поиск по имени или логину"
          value={search} onChange={event => setSearch(event.target.value)} />
      </label>
      <select aria-label="Статус" value={status} onChange={event => setStatus(event.target.value)}>
        <option value="all">Все статусы</option>
        <option value="active">Активные</option>
        <option value="blocked">Заблокированные</option>
      </select>
    </div>
    {error && <p role="alert">{error}</p>}
    {loading ? <p role="status">Загрузка пользователей…</p> :
      <AccountList users={visible} currentId={account.id} busy={busy} update={update} />}
    {creating && <CreateAccount created={created} close={() => setCreating(false)} />}
  </main>
}

type ListProps = {
  users: Account[]
  currentId: string
  busy: boolean
  update: (user: Account, changes: { role: Role } | { isActive: boolean }) => void
}

function AccountList({ users, currentId, busy, update }: ListProps) {
  if (!users.length) return <p className="empty-accounts" role="status">Пользователи не найдены</p>
  return <div className="account-list">
    <div className="account-row account-labels" aria-hidden="true">
      <span>Пользователь</span><span>Роль</span><span>Статус</span><span>Доступ</span>
    </div>
    {users.map(user => {
      const self = user.id === currentId
      return <div className="account-row" key={user.id}>
        <div className="account-name">
          <span className="avatar" aria-hidden="true">{user.initials.toUpperCase()}</span>
          <div>{user.name}<small>{user.login}</small></div>
        </div>
        {self ? <span>{roles[user.role]}</span> :
          <select aria-label={'Роль ' + user.login} value={user.role} disabled={busy}
            onChange={event => update(user, { role: event.target.value as Role })}>{options}</select>}
        <span className={user.isActive ? 'account-state' : 'account-state blocked'}>
          {user.isActive ? 'Активен' : 'Заблокирован'}
        </span>
        {self ? <small>Ваш аккаунт</small> :
          <button type="button" disabled={busy} className={user.isActive ? 'danger' : 'restore'}
            onClick={() => update(user, { isActive: !user.isActive })}>
            {user.isActive ? 'Заблокировать' : 'Разблокировать'}
          </button>}
      </div>
    })}
  </div>
}

function CreateAccount({ created, close }: { created: (account: Account) => void; close: () => void }) {
  const [newRole, setNewRole] = useState('Student')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => { dialog.current?.showModal() }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try { created(await api<Account>('accounts', post(fields))) }
    catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }

  return <dialog ref={dialog} aria-labelledby="create-title" className="create-account"
    onCancel={event => { if (busy) event.preventDefault() }} onClose={close}>
    <form onSubmit={submit}>
      <h2 id="create-title">Создать аккаунт</h2>
      <label>Роль<select name="role" value={newRole} onChange={event => setNewRole(event.target.value)}>{options}</select></label>
      <label>Логин
        <input name="login" required maxLength={64} placeholder={newRole === 'Student' ? 's000123250' : 'Логин'}
          pattern={newRole === 'Student' ? 's[0-9]{2,50}' : undefined} />
        {newRole === 'Student' && <small>Латинская s и номер студента, включая начальные нули</small>}
      </label>
      <label>Имя<input name="name" required maxLength={80} /></label>
      <label>Пароль<input name="password" type="password" required minLength={10} maxLength={128} autoComplete="new-password" /></label>
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button type="button" disabled={busy} onClick={close}>Отмена</button>
        <button className="primary" disabled={busy}>{busy ? 'Создаём…' : 'Создать'}</button>
      </div>
    </form>
  </dialog>
}
