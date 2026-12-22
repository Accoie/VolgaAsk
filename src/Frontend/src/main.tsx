import { lazy, Suspense, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { login, currentAccount } from './accounts/accountApi'
import { errorMessage } from './shared/http/errors'
import { type Account } from './accounts/accountTypes'
import { SettingsButton } from './shared/SettingsButton'
import { GuestChat, type Example } from './chat/ChatWelcome'
import { Brand } from './shared/Brand'
import './styles.css'
import './theme.css'
import './workspace.css'
import './people.css'
import { WorkspaceIcon } from './shared/WorkspaceIcon'

const Workspace = lazy(() => import('./workspace/Workspace'))

function Login({
  signedIn,
  themeToggle,
  back,
}: {
  signedIn: (account: Account) => void
  themeToggle: ReactNode
  back: () => void
}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      signedIn(await login(new FormData(e.currentTarget)))
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="shell">
      <main className="login">
        <form className="card" onSubmit={submit}>
          <div className="login-brand">
            <Brand showEmblem />
            <SettingsButton>{themeToggle}</SettingsButton>
          </div>
          <h1>Вход в чат</h1>
          <LoginCredentials />
          {error && <p role="alert">{error}</p>}
          <button className="primary" disabled={busy}>
            Войти
          </button>
          <button type="button" disabled={busy} onClick={back}>
            Назад к чату
          </button>
        </form>
      </main>
    </div>
  )
}

function App() {
  const [account, setAccount] = useState<Account | null>()
  const [loginOpen, setLoginOpen] = useState(false)
  const [example, setExample] = useState<Example>()
  const themeToggle = useThemeToggle()
  useEffect(() => listenForSession(setAccount, expire), [])
  function expire() {
    setAccount(null)
    setExample(undefined)
  }
  if (account === undefined) return <main className="login">Загрузка…</main>

  if (account)
    return (
      <Suspense fallback={<main className="login">Загрузка…</main>}>
        <Workspace key={account.id} account={account} example={example} signedOut={expire} themeToggle={themeToggle} />
      </Suspense>
    )
  if (loginOpen)
    return (
      <Login
        themeToggle={themeToggle}
        back={() => setLoginOpen(false)}
        signedIn={(user) => {
          setLoginOpen(false)
          setAccount(user)
        }}
      />
    )
  return (
    <GuestChat
      themeToggle={themeToggle}
      signIn={(selected) => {
        setExample(selected)
        setLoginOpen(true)
      }}
    />
  )
}

createRoot(document.getElementById('root')!).render(<App />)

function LoginCredentials() {
  return (
    <>
      {' '}
      <label>
        Логин
        <input
          autoFocus
          name="login"
          maxLength={64}
          required
          placeholder="Студентам — s и номер студента"
          autoComplete="username"
        />
      </label>
      <label>
        Пароль
        <input name="password" type="password" required maxLength={128} autoComplete="current-password" />
      </label>
    </>
  )
}

function useThemeToggle() {
  const [dark, setDark] = useState(() => localStorage.getItem('volgaask.theme') === 'dark')
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('volgaask.theme', dark ? 'dark' : 'light')
  }, [dark])
  const themeLabel = dark ? 'Включить светлую тему' : 'Включить тёмную тему'
  const themeToggle = (
    <button
      type="button"
      className="theme-toggle"
      aria-label={themeLabel}
      title={themeLabel}
      onClick={() => setDark((value) => !value)}
    >
      <WorkspaceIcon name={dark ? 'sun' : 'moon'} />
      {themeLabel}
    </button>
  )
  return themeToggle
}

function listenForSession(signedIn: (user: Account) => void, expire: () => void) {
  window.addEventListener('session-expired', expire)
  currentAccount().then(signedIn).catch(expire)
  return () => window.removeEventListener('session-expired', expire)
}
