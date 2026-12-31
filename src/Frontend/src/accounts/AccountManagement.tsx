import { AccountsSkeleton } from '../shared/Skeletons'
import { useOperation } from '../shared/useOperation'
import { searchDelayMs, useResource } from '../shared/useResource'
import { Pagination } from '../shared/Pagination'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  buildAccountsUrl,
  createAccount,
  updateAccount,
  type AccountChange,
  type AccountDirectoryPage,
  type AccountStatus,
} from './accountApi'
import { roles, type Account, type Role } from './accountTypes'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'

const filters = { all: 'Все', Student: 'Студенты', Employee: 'Сотрудники', Admin: 'Администраторы' }
type AccountFilter = keyof typeof filters
const options = Object.entries(roles).map(([role, name]) => (
  <option value={role} key={role}>
    {name}
  </option>
))

function useAccountDirectory() {
  const { page, setPage, filter, search, status, createFilterHandler, resetFilters } = useAccountFilters()
  const { busy, execute, error } = useOperation()
  const [creating, setCreating] = useState(false)

  const url = buildAccountsUrl(page, filter, status, search)
  const {
    value: results,
    error: loadError,
    loading,
    reload,
  } = useResource<AccountDirectoryPage>(url, 'accounts', search.trim() ? searchDelayMs : 0)
  const counts = {
    all: results?.total,
    Student: results?.students,
    Employee: results?.employees,
    Admin: results?.administrators,
  }

  function applyAccountChanges(user: Account, changes: AccountChange) {
    void execute(async () => {
      await updateAccount(user.id, changes)
      reload()
    })
  }

  function handleAccountCreated(user: Account) {
    resetFilters(user.login)
    reload()
    setCreating(false)
  }

  return {
    filters: {
      filter,
      search,
      status,
      counts,
      selectRole: createFilterHandler('filter'),
      searchUsers: createFilterHandler('search'),
      selectStatus: createFilterHandler('status'),
    },
    page: { results, setPage, loading },
    actions: { busy, applyAccountChanges, handleAccountCreated, creating, setCreating },
    error: error || loadError,
  }
}

export default function AccountManagement({ account }: { account: Account }) {
  const directory = useAccountDirectory()
  const { results, setPage, loading } = directory.page
  const { busy, applyAccountChanges, handleAccountCreated, creating, setCreating } = directory.actions
  const { error } = directory
  return (
    <main className="management people-page accounts">
      <header>
        <h1>Пользователи</h1>
        <button className="primary" disabled={busy || loading} onClick={() => setCreating(true)}>
          <Icon name="plus" />
          Создать аккаунт
        </button>
      </header>
      <AccountFilters {...directory.filters} />
      {error && <p role="alert">{error}</p>}
      {loading ? (
        <AccountsSkeleton />
      ) : (
        results && (
          <AccountList users={results.items} currentId={account.id} busy={busy} onAccountChange={applyAccountChanges} />
        )
      )}
      {results && (
        <Pagination
          label="Страницы пользователей"
          page={results.page}
          pageCount={results.pageCount}
          disabled={busy || loading}
          onChange={setPage}
        />
      )}
      {creating && <CreateAccountForm onAccountCreated={handleAccountCreated} onClose={() => setCreating(false)} />}
    </main>
  )
}

type AccountListProps = {
  users: Account[]
  currentId: string
  busy: boolean
  onAccountChange: (user: Account, changes: AccountChange) => void
}

function AccountList({ users, currentId, busy, onAccountChange }: AccountListProps) {
  if (!users.length)
    return (
      <p className="empty-accounts" role="status">
        Пользователи не найдены
      </p>
    )
  return (
    <div className="account-list">
      <div className="account-row account-labels" aria-hidden="true">
        <span>Пользователь</span>
        <span>Роль</span>
        <span>Статус</span>
        <span>Доступ</span>
      </div>
      {users.map((user) => (
        <AccountRow key={user.id} user={user} currentId={currentId} busy={busy} onAccountChange={onAccountChange} />
      ))}
    </div>
  )
}

function CreateAccountForm({
  onAccountCreated,
  onClose,
}: {
  onAccountCreated: (account: Account) => void
  onClose: () => void
}) {
  const { busy, execute, error } = useOperation()
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  async function handleCreateAccountSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    await execute(async () => onAccountCreated(await createAccount(fields)))
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby="create-title"
      className="create-account"
      onCancel={(event) => {
        if (busy) event.preventDefault()
      }}
      onClose={onClose}
    >
      <form onSubmit={(event) => void handleCreateAccountSubmit(event)}>
        <h2 id="create-title">Создать аккаунт</h2>
        <AccountFormFields />
        {error && <p role="alert">{error}</p>}
        <div className="actions">
          <button type="button" disabled={busy} onClick={onClose}>
            Отмена
          </button>
          <button className="primary" disabled={busy}>
            {busy ? 'Создаём…' : 'Создать'}
          </button>
        </div>
      </form>
    </dialog>
  )
}

function AccountFilters({
  filter,
  search,
  status,
  counts,
  selectRole,
  searchUsers,
  selectStatus,
}: ReturnType<typeof useAccountDirectory>['filters']) {
  return (
    <>
      {' '}
      <div className="role-filters" role="group" aria-label="Фильтр по роли">
        {(Object.keys(filters) as AccountFilter[]).map((key) => (
          <button key={key} aria-pressed={filter === key} onClick={() => selectRole(key)}>
            {filters[key]}
            <span>{counts[key] ?? '–'}</span>
          </button>
        ))}
      </div>
      <div className="account-tools">
        <label>
          <Icon name="search" />
          <input
            type="search"
            aria-label="Поиск по имени или логину"
            placeholder="Поиск по имени или логину"
            value={search}
            onChange={(event) => searchUsers(event.target.value)}
          />
        </label>
        <select
          aria-label="Статус"
          value={status}
          onChange={(event) => selectStatus(event.target.value as AccountStatus)}
        >
          <option value="all">Все статусы</option>
          <option value="active">Активные</option>
          <option value="blocked">Заблокированные</option>
        </select>
      </div>
    </>
  )
}

type DirectoryFilters = { filter: AccountFilter; search: string; status: AccountStatus }
const defaultFilters: DirectoryFilters = { filter: 'all', search: '', status: 'all' }

function useAccountFilters() {
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState(defaultFilters)
  function createFilterHandler<K extends keyof DirectoryFilters>(key: K) {
    return (value: DirectoryFilters[K]) => {
      setFilters((current) => ({ ...current, [key]: value }))
      setPage(1)
    }
  }
  function resetFilters(login: string) {
    setFilters({ ...defaultFilters, search: login })
    setPage(1)
  }
  return { ...filters, page, setPage, createFilterHandler, resetFilters }
}

function AccountRow({ user, currentId, busy, onAccountChange }: Omit<AccountListProps, 'users'> & { user: Account }) {
  const self = user.id === currentId
  return (
    <div className="account-row" key={user.id}>
      <div className="account-name">
        <span className="avatar" aria-hidden="true">
          {user.initials.toUpperCase()}
        </span>
        <div>
          {user.name}
          <small>{user.login}</small>
        </div>
      </div>
      {self ? (
        <span>{roles[user.role]}</span>
      ) : (
        <select
          aria-label={'Роль ' + user.login}
          value={user.role}
          disabled={busy}
          onChange={(event) => onAccountChange(user, { role: event.target.value as Role })}
        >
          {options}
        </select>
      )}
      <span className={user.isActive ? 'account-state' : 'account-state blocked'}>
        {user.isActive ? 'Активен' : 'Заблокирован'}
      </span>
      {self ? (
        <small>Ваш аккаунт</small>
      ) : (
        <button
          type="button"
          disabled={busy}
          className={user.isActive ? 'danger' : 'restore'}
          onClick={() => onAccountChange(user, { isActive: !user.isActive })}
        >
          {user.isActive ? 'Заблокировать' : 'Разблокировать'}
        </button>
      )}
    </div>
  )
}

function AccountFormFields() {
  const [newRole, setNewRole] = useState('Student')
  return (
    <>
      <label>
        Роль
        <select name="role" value={newRole} onChange={(event) => setNewRole(event.target.value)}>
          {options}
        </select>
      </label>
      <label>
        Логин
        <input name="login" required maxLength={64} pattern={newRole === 'Student' ? 's[0-9]{2,50}' : undefined} />
        {newRole === 'Student' && <small>Латинская s и номер студента, включая начальные нули</small>}
      </label>
      <label>
        Имя
        <input name="name" required maxLength={80} />
      </label>
      <label>
        Пароль
        <input name="password" type="password" required minLength={10} maxLength={128} autoComplete="new-password" />
      </label>
    </>
  )
}
