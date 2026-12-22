import { useObservable } from '../shared/observable'

import { useRef, useLayoutEffect, type RefObject } from 'react'
import { MarkdownText } from './MarkdownText'

import { ChatComposer } from './ChatComposer'
import { Greeting, Suggestions } from './ChatWelcome'
import { ChatMessage, ReplyProgress } from './ChatMessage'
import { useConversationScroll } from './useChatHistory'
import type { ChatSession, Reply } from './useChatSession'
import { type Turn } from './chatTypes'

export function ChatPage({ session, name }: { session: ChatSession; name: string }) {
  const { composer, history, pending, busy, error, send } = session
  const input = useRef<HTMLTextAreaElement>(null)
  const welcome = !history.turns.length && !pending && !session.loading

  function revise(turn: Turn) {
    composer.setRevision(turn)
    composer.setMode('document')
    input.current?.focus()
  }

  return (
    <main className={welcome ? 'chat start' : 'chat'}>
      {welcome ? <Greeting name={name} /> : <Conversation session={session} revise={revise} />}
      <ChatComposer state={composer} composer={input} busy={busy} error={error} send={send} />
      {welcome && (
        <Suggestions
          choose={(suggestion) => {
            composer.draft.set(suggestion.text)
            composer.setMode(suggestion.mode)
            input.current?.focus()
          }}
        />
      )}
    </main>
  )
}

function PendingReply({ reply, container }: { reply: Reply; container: RefObject<HTMLElement | null> }) {
  const { answer, status } = useObservable(reply.progress)
  useLayoutEffect(() => {
    const view = container.current
    if (view) view.scrollTop = view.scrollHeight
  }, [answer, status, container])
  return (
    <article>
      <div className="question">{reply.question}</div>
      <div className="answer">
        {answer && <MarkdownText text={answer} />}
        <ReplyProgress answer={answer} status={status} />
      </div>
    </article>
  )
}

function Conversation({ session, revise }: { session: ChatSession; revise: (turn: Turn) => void }) {
  const { composer, history, pending, busy, send } = session
  const { conversation, preservePosition } = useConversationScroll(history.turns, pending?.question)
  const activeFileId = history.turns.at(-1)?.activeFileId
  const messageProps = { activeFileId, chatId: history.id, busy, revising: !!composer.revision, send, revise }

  return (
    <section className="conversation" ref={conversation}>
      <div className="thread">
        {history.hasEarlier && !busy && (
          <button
            className="back-button"
            disabled={history.loadingEarlier}
            onClick={() => void history.loadEarlierMessages(preservePosition)}
          >
            {history.loadingEarlier ? 'Загрузка…' : 'Предыдущие сообщения'}
          </button>
        )}
        {history.turns.map((turn, index) => (
          <ChatMessage key={turn.id} {...messageProps} turn={turn} active={index === history.turns.length - 1 && !pending} />
        ))}
        {pending && <PendingReply reply={pending} container={conversation} />}
      </div>
    </section>
  )
}
