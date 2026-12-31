import { WelcomeSkeleton } from './shared/Skeletons'
import { ResourceProvider } from './shared/ResourceProvider'
import { lazy, Suspense, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { login, fetchCurrentAccount } from './accounts/accountApi'
import { errorMessage } from './shared/http/errors'
import { type Account } from './accounts/accountTypes'
import { SettingsButton } from './shared/SettingsButton'
import { GuestChat, type ChatSuggestion } from './chat/ChatWelcome'
import { Brand } from './shared/Brand'
import './styles.css'
import './theme.css'
import './workspace.css'
import './people.css'
import { WorkspaceIcon } from './shared/WorkspaceIcon'

const Workspace = lazy(() => import('./workspace/Workspace'))

function LoginForm({
  onSignedIn,
  themeToggle,
  onBack,
}: {
  onSignedIn: (account: Account) => void
  themeToggle: ReactNode
  onBack: () => void
}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function handleLoginSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      onSignedIn(await login(new FormData(event.currentTarget)))
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="shell">
      <main className="login">
        <form className="card" onSubmit={(event) => void handleLoginSubmit(event)}>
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
          <button type="button" disabled={busy} onClick={onBack}>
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
  const [example, setExample] = useState<ChatSuggestion>()
  const themeToggle = useThemeToggle()
  useEffect(() => initializeAccountSession(setAccount, handleSessionExpired), [])
  function handleSessionExpired() {
    setAccount(null)
    setExample(undefined)
  }
  if (account === undefined) return <WelcomeSkeleton />

  if (account)
    return (
      <Suspense fallback={<WelcomeSkeleton />}>
        <ResourceProvider key={account.id}>
          <Workspace
            account={account}
            example={example}
            onSignOut={handleSessionExpired}
            themeToggle={themeToggle}
          />
        </ResourceProvider>
      </Suspense>
    )
  if (loginOpen)
    return (
      <LoginForm
        themeToggle={themeToggle}
        onBack={() => setLoginOpen(false)}
        onSignedIn={(user) => {
          setLoginOpen(false)
          setAccount(user)
        }}
      />
    )
  return (
    <ResourceProvider>
      <GuestChat
        themeToggle={themeToggle}
        onSignIn={(selected) => {
          setExample(selected)
          setLoginOpen(true)
        }}
      />
    </ResourceProvider>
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
      onClick={(event) => {
        event.currentTarget.closest<HTMLElement>('[popover]')?.hidePopover?.()
        setDark((value) => !value)
      }}
    >
      <WorkspaceIcon name={dark ? 'sun' : 'moon'} />
      {themeLabel}
    </button>
  )
  return themeToggle
}

function initializeAccountSession(signedIn: (user: Account) => void, handleSessionExpired: () => void) {
  window.addEventListener('session-expired', handleSessionExpired)
  fetchCurrentAccount().then(signedIn).catch(handleSessionExpired)
  return () => window.removeEventListener('session-expired', handleSessionExpired)
}
