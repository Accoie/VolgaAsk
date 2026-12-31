import { SuggestionsSkeleton } from '../shared/Skeletons'
import type { ReactNode } from 'react'
import { SettingsButton } from '../shared/SettingsButton'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import { useResource } from '../shared/useResource'
import { buildSuggestions, intentActions, type ChatSuggestion, type SuggestionTopics } from './suggestions'

export type { ChatSuggestion } from './suggestions'

export function ChatGreeting({ name }: { name?: string }) {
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
        <span className="brand-emblem" role="img" aria-label="Волгатех" />
      </div>
    </div>
  )
}

export function ChatSuggestions({ onChooseSuggestion }: { onChooseSuggestion: (example: ChatSuggestion) => void }) {
  const { value, loading } = useResource<SuggestionTopics>('chats/suggestions', 'suggestions')
  if (loading) return <SuggestionsSkeleton />
  if (!value) return null
  return <SuggestionList items={buildSuggestions(value)} onChooseSuggestion={onChooseSuggestion} />
}

function SuggestionList({
  items,
  onChooseSuggestion,
}: {
  items: ChatSuggestion[]
  onChooseSuggestion: (example: ChatSuggestion) => void
}) {
  if (!items.length) return null
  return (
    <section className="suggestions">
      <h2>С чего начать</h2>
      {items.map((example) => (
        <button key={example.text} onClick={() => onChooseSuggestion(example)}>
          <Icon name={example.mode === 'document' ? 'doc' : 'help'} />
          <span title={example.text}>{example.text}</span>
          <Icon name="arrow" />
        </button>
      ))}
    </section>
  )
}

export function GuestChat({
  onSignIn,
  themeToggle,
}: {
  onSignIn: (example?: ChatSuggestion) => void
  themeToggle: ReactNode
}) {
  return (
    <div className="shell">
      <div className="guest-settings">
        <SettingsButton>{themeToggle}</SettingsButton>
      </div>
      <div className="layout">
        <main className="chat start guest-chat">
          <ChatGreeting />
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
                  <button className="primary" onClick={() => onSignIn()}>
                    Войти <Icon name="arrow" />
                  </button>
                </div>
              </div>
            </div>
          </div>
          <SuggestionList
            items={intentActions.map((action) => ({ mode: action.mode, text: action.label }))}
            onChooseSuggestion={({ mode }) => onSignIn({ mode, text: '' })}
          />
        </main>
      </div>
    </div>
  )
}
