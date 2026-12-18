import { useRef } from 'react'
import { ChatComposer } from './ChatComposer'
import { Greeting, Suggestions } from './ChatWelcome'
import { ChatMessage } from './ChatMessage'
import { useConversationScroll } from './useChatHistory'
import type { ChatSession } from './useChatSession'
import type { Turn } from '../shared/api'

export function ChatPage({ session, name }: { session: ChatSession; name: string }) {
  const { composer, history, pending, busy, error, send } = session
  const input = useRef<HTMLTextAreaElement>(null)
  const welcome = !history.turns.length && !pending && !session.loading
  const { conversation, preservePosition } = useConversationScroll(history.turns, pending?.turn)

  function revise(turn: Turn) {
    composer.setRevision(turn)
    composer.setMode('document')
    input.current?.focus()
  }

  const messageProps = { chatId: history.id, busy, revising: !!composer.revision, send, revise }
  return <main className={welcome ? 'chat start' : 'chat'}>
    {welcome ? <Greeting name={name} /> : <section className="conversation" ref={conversation}>
      <div className="thread">
        {history.hasEarlier && !busy && <button className="back-button" disabled={history.loadingEarlier}
          onClick={() => void history.load(history.id, preservePosition)}>
          {history.loadingEarlier ? 'Загрузка…' : 'Предыдущие сообщения'}
        </button>}
        {history.turns.map((turn, index) => <ChatMessage key={turn.id} {...messageProps} turn={turn}
          active={index === history.turns.length - 1 && !pending} />)}
        {pending && <ChatMessage {...messageProps} turn={pending.turn} active={false} progress={pending.status} />}
      </div>
    </section>}
    <ChatComposer state={composer} composer={input} busy={busy} welcome={welcome} error={error} send={send} />
    {welcome && <Suggestions choose={suggestion => {
      composer.setDraft(suggestion.text)
      composer.setMode(suggestion.mode)
      input.current?.focus()
    }} />}
  </main>
}
