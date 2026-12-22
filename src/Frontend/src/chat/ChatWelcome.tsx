import type { ReactNode } from 'react'
import { SettingsButton } from '../shared/SettingsButton'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import university from '../assets/volgatech.jpg'
import { useResource } from '../shared/useResource'
import { buildSuggestions, intentActions, type Example, type SuggestionTopics } from './suggestions'

export type { Example } from './suggestions'

export function Greeting({ name }: { name?: string }) {
  return (
    <div className="greeting">
      <div>
        <h1>
          {name ? (
            <>
              Привет, <em>{name}!</em>
            </>
          ) : (
            <>
              Привет! Я <em>VolgaAsk</em>
            </>
          )}
        </h1>
        <p>Что хотите узнать или оформить в Волгатехе?</p>
      </div>
      <div className="campus">
        <img src={university} alt="Волгатех" />
      </div>
    </div>
  )
}

export function Suggestions({ choose }: { choose: (example: Example) => void }) {
  const { value } = useResource<SuggestionTopics>('chats/suggestions')
  if (!value) return null
  return <SuggestionList items={buildSuggestions(value)} choose={choose} />
}

function SuggestionList({ items, choose }: { items: Example[]; choose: (example: Example) => void }) {
  if (!items.length) return null
  return (
    <section className="suggestions">
      <h2>С чего начать</h2>
      {items.map((example) => (
        <button key={example.text} onClick={() => choose(example)}>
          <Icon name={example.mode === 'document' ? 'doc' : 'help'} />
          <span title={example.text}>{example.text}</span>
          <Icon name="arrow" />
        </button>
      ))}
    </section>
  )
}

export function GuestChat({ signIn, themeToggle }: { signIn: (example?: Example) => void; themeToggle: ReactNode }) {
  return (
    <div className="shell">
      <div className="guest-settings">
        <SettingsButton>{themeToggle}</SettingsButton>
      </div>
      <div className="layout">
        <main className="chat start guest-chat">
          <Greeting />
          <div className="compose-area">
            <div className="compose">
              <div className="guest-preview">
                <textarea
                  disabled
                  rows={2}
                  aria-label="Сообщение"
                  aria-describedby="registration-help"
                  placeholder="Войдите, чтобы написать сообщение"
                />
                <div className="compose-controls">
                  <p id="registration-help">Нет аккаунта? Для регистрации обратитесь к администратору Волгатеха.</p>
                  <button className="primary" onClick={() => signIn()}>
                    Войти <Icon name="arrow" />
                  </button>
                </div>
              </div>
            </div>
          </div>
          <SuggestionList
            items={intentActions.map((action) => ({ mode: action.mode, text: action.label }))}
            choose={({ mode }) => signIn({ mode, text: '' })}
          />
        </main>
      </div>
    </div>
  )
}
