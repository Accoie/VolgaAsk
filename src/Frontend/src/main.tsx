import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { api, post, type Account } from './api'
import { SettingsButton } from './WorkspaceNavigation'
import { GuestChat, type Example } from './ChatWelcome'
import { Workspace } from './Workspace'
import { Brand } from './Brand'
import './styles.css'
import './theme.css'
import './workspace.css'
import './people.css'
import { WorkspaceIcon } from './WorkspaceIcon'

function Login({ signedIn, themeToggle, back }: {
  signedIn: (account: Account) => void; themeToggle: ReactNode; back: () => void
}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const data = Object.fromEntries(new FormData(e.currentTarget))
      signedIn(await api<Account>('auth/login', post(data)))
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  return <div className="shell"><main className="login">
    <form className="card" onSubmit={submit}>
      <div className="login-brand"><Brand showEmblem /><SettingsButton>{themeToggle}</SettingsButton></div>
      <h1>Вход в чат</h1>
      <label>Логин<input autoFocus name="login" maxLength={64} required placeholder="s000123250 или обычный логин" autoComplete="username" /></label>
      <label>Пароль<input name="password" type="password" required maxLength={128} autoComplete="current-password" /></label>
      {error && <p role="alert">{error}</p>}<button className="primary" disabled={busy}>Войти</button>
      <button type="button" disabled={busy} onClick={back}>Назад к чату</button>
    </form></main></div>
}

function App() {
  const [account, setAccount] = useState<Account | null>()
  const [loginOpen, setLoginOpen] = useState(false)
  const [example, setExample] = useState<Example>()
  const [dark, setDark] = useState(() => localStorage.getItem('volgaask.theme') === 'dark')
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('volgaask.theme', dark ? 'dark' : 'light')
  }, [dark])
  useEffect(() => {
    const expire = () => {
      setAccount(null)
      setExample(undefined)
    }
    window.addEventListener('session-expired', expire)
    api<Account>('auth/me').then(setAccount).catch(expire)
    return () => window.removeEventListener('session-expired', expire)
  }, [])
  if (account === undefined) return <main className="login">Загрузка…</main>
  const themeLabel = dark ? 'Включить светлую тему' : 'Включить тёмную тему'
  const themeToggle = <button type="button" className="theme-toggle" aria-label={themeLabel} title={themeLabel}
    onClick={() => setDark(value => !value)}>
    <WorkspaceIcon name={dark ? 'sun' : 'moon'} />{themeLabel}
  </button>
  if (account) return <Workspace key={account.id} account={account} example={example}
    signedOut={() => { setAccount(null); setExample(undefined) }} themeToggle={themeToggle} />
  if (loginOpen) return <Login themeToggle={themeToggle} back={() => setLoginOpen(false)}
    signedIn={user => { setLoginOpen(false); setAccount(user) }} />
  return <GuestChat themeToggle={themeToggle} signIn={selected => {
    setExample(selected)
    setLoginOpen(true)
  }} />
}

createRoot(document.getElementById('root')!).render(<App />)
