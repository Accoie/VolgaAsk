import type { ReactNode } from 'react'
import { SettingsButton } from '../shared/SettingsButton'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import university from '../assets/volgatech.jpg'

const suggestions = [
  { mode: 'document', text: 'Хочу оформить заявление на материальную помощь' },
  { mode: 'question', text: 'Как рассчитывается оценка по системе РИТМ?' },
  { mode: 'question', text: 'Где заказать справку о месте обучения?' },
] as const

export type Example = typeof suggestions[number]

export function Greeting({ name }: { name?: string }) {
  return <div className="greeting">
    <div>
      <h1>{name ? <>Привет, <em>{name}!</em></> : <>Привет! Я <em>VolgaAsk</em></>}</h1>
      <p>Что хотите узнать или оформить в Волгатехе?</p>
    </div>
    <div className="campus"><img src={university} alt="Волгатех" /></div>
  </div>
}

export function Suggestions({ choose }: { choose: (example: Example) => void }) {
  return <section className="suggestions">
    <h2>С чего начать</h2>
    {suggestions.map(example => <button key={example.text} onClick={() => choose(example)}>
      <Icon name={example.mode === 'document' ? 'doc' : 'help'} />
      <span>{example.text}</span>
      <Icon name="arrow" />
    </button>)}
  </section>
}

export function GuestChat({ signIn, themeToggle }: {
  signIn: (example?: Example) => void; themeToggle: ReactNode
}) {
  return <div className="shell">
    <div className="guest-settings"><SettingsButton>{themeToggle}</SettingsButton></div>
    <div className="layout">
      <main className="chat start guest-chat">
        <Greeting />
        <div className="compose-area"><div className="compose">
          <div className="guest-preview">
            <textarea disabled rows={2} aria-label="Сообщение" aria-describedby="registration-help"
              placeholder="Войдите, чтобы написать сообщение" />
            <div className="compose-controls">
              <p id="registration-help">Нет аккаунта? Для регистрации обратитесь к администратору Волгатеха.</p>
              <button className="primary" onClick={() => signIn()}>Войти <Icon name="arrow" /></button>
            </div>
          </div>
        </div></div>
        <Suggestions choose={signIn} />
      </main>
    </div>
  </div>
}
