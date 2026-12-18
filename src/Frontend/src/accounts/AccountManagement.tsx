import { searchDelayMs, useResource } from '../shared/useResource'
import { Pagination } from '../shared/Pagination'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { api, errorMessage, post, roles, type Account, type Role } from '../shared/api'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'

const filters = { all: 'Все', Student: 'Студенты', Employee: 'Сотрудники', Admin: 'Администраторы' }
type Filter = keyof typeof filters
const options = Object.entries(roles).map(([role, name]) => <option value={role} key={role}>{name}</option>)

type AccountPage = {
  items: Account[]
  total: number
  page: number
  pageCount: number
  students: number
  employees: number
  administrators: number
}

function accountsUrl(page: number, filter: Filter, status: string, search: string) {
  const params = new URLSearchParams({ page: String(page) })
  if (filter !== 'all') params.set('role', filter)
  if (status !== 'all') params.set('isActive', String(status === 'active'))
  if (search.trim()) params.set('search', search.trim())
  return 'accounts?' + params
}

function useAccountDirectory() {
  const [page, setPage] = useState(1)
  const [filter, setFilter] = useState<Filter>('all')
  const [status, setStatus] = useState('all')
  const [search, setSearch] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [creating, setCreating] = useState(false)

  const url = accountsUrl(page, filter, status, search)
  const { value: results, error: loadError, loading, reload } = useResource<AccountPage>(url, search.trim() ? searchDelayMs : 0)
  const counts = { all: results?.total, Student: results?.students, Employee: results?.employees, Admin: results?.administrators }

  async function update(user: Account, changes: { role: Role } | { isActive: boolean }) {
    const setting = 'role' in changes ? 'role' : 'access'
    setBusy(true)
    setError('')
    try {
      await api(`accounts/${user.id}/${setting}`, { ...post(changes), method: 'PUT' })
      reload()
    } catch (e) { setError(errorMessage(e)) }
    finally { setBusy(false) }
  }

  function created(user: Account) {
    setFilter('all')
    setStatus('all')
    setSearch(user.login)
    setPage(1)
    reload()
    setCreating(false)
  }

  return { page, setPage, filter, setFilter, search, setSearch, status, setStatus, counts, loading, busy,
    results, update, created, creating, setCreating, error: error || loadError }
}

export default function AccountManagement({ account }: { account: Account }) {
  const { setPage, filter, setFilter, search, setSearch, status, setStatus, counts, loading, busy,
    results, update, created, creating, setCreating, error } = useAccountDirectory()
  return <main className="management people-page accounts">
    <header>
      <h1>Пользователи</h1>
      <button className="primary" disabled={busy || loading} onClick={() => setCreating(true)}>
        <Icon name="plus" />Создать аккаунт
      </button>
    </header>
    <div className="role-filters" role="group" aria-label="Фильтр по роли">
      {(Object.keys(filters) as Filter[]).map(key =>
        <button key={key} aria-pressed={filter === key} onClick={() => { setFilter(key); setPage(1) }}>
          {filters[key]}<span>{counts[key] ?? '–'}</span>
        </button>)}
    </div>
    <div className="account-tools">
      <label><Icon name="search" />
        <input type="search" aria-label="Поиск по имени или логину" placeholder="Поиск по имени или логину"
          value={search} onChange={event => { setSearch(event.target.value); setPage(1) }} />
      </label>
      <select aria-label="Статус" value={status} onChange={event => { setStatus(event.target.value); setPage(1) }}>
        <option value="all">Все статусы</option>
        <option value="active">Активные</option>
        <option value="blocked">Заблокированные</option>
      </select>
    </div>
    {error && <p role="alert">{error}</p>}
    {loading ? <p role="status">Загрузка пользователей…</p> :
      results && <AccountList users={results.items} currentId={account.id} busy={busy} update={update} />}
    {results && <Pagination label="Страницы пользователей" page={results.page} pageCount={results.pageCount}
      disabled={busy || loading} onChange={setPage} />}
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
    catch (e) { setError(errorMessage(e)) }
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
