import { TemplateCatalogButton } from './TemplateCatalog'
import { ConversationSkeleton } from '../shared/Skeletons'
import { useObservable } from '../shared/observable'

import { useLayoutEffect, type RefObject } from 'react'
import { MarkdownText } from './MarkdownText'

import { ChatComposer } from './ChatComposer'
import { ChatGreeting, ChatSuggestions } from './ChatWelcome'
import { ChatMessage } from './ChatMessage'
import { ReplyProgress } from './ReplyProgress'
import { scrollConversation, useConversationScroll } from './useChatHistory'
import type { ChatSession, PendingChatReply } from './useChatSession'
import { type Turn } from './chatTypes'

export function ChatPage({ session, name }: { session: ChatSession; name: string }) {
  const { composer, history, pending, busy, error, send } = session
  const welcome = !history.turns.length && !pending && !session.loading

  function startDocumentRevision(turn: Turn) {
    composer.setRevision(turn)
    composer.setMode('document')
  }

  return (
    <main className={welcome ? 'chat start' : 'chat'}>
      {welcome ? <ChatGreeting name={name} /> : <ChatConversation session={session} onRevise={startDocumentRevision} />}
      <ChatComposer state={composer} busy={busy} error={error} send={send} />
      {welcome && <TemplateCatalogButton send={send} busy={busy} />}
      {welcome && (
        <ChatSuggestions
          onChooseSuggestion={(suggestion) => {
            composer.draft.set(suggestion.text)
            composer.setMode(suggestion.mode)
          }}
        />
      )}
    </main>
  )
}

function PendingReply({ reply, container }: { reply: PendingChatReply; container: RefObject<HTMLElement | null> }) {
  const { answer, status } = useObservable(reply.progress)
  useLayoutEffect(() => {
    const view = container.current
    if (view) scrollConversation(view)
  }, [answer, status, container])
  return (
    <article>
      <div className="question">{reply.question}</div>
      <div className="answer">
        {answer && <MarkdownText text={answer} />}
        {!answer && <ReplyProgress key={reply.question} mode={reply.mode} status={status} />}
      </div>
    </article>
  )
}

function ChatConversation({ session, onRevise }: { session: ChatSession; onRevise: (turn: Turn) => void }) {
  const { composer, history, pending, busy, send } = session
  const { conversation, preserveScrollPosition } = useConversationScroll(history.turns, pending?.question)
  const activeFileId = history.turns.at(-1)?.activeFileId
  const messageProps = { activeFileId, chatId: history.id, busy, revising: !!composer.revision, send, onRevise }

  return (
    <section className="conversation" ref={conversation}>
      <div className="thread">
        {history.loading && !history.turns.length && !pending && <ConversationSkeleton />}
        {history.hasEarlier && !busy && (
          <button
            className="load-more"
            disabled={history.loadingEarlier}
            onClick={() => void history.loadEarlierMessages(preserveScrollPosition)}
          >
            {history.loadingEarlier ? 'Загрузка…' : 'Предыдущие сообщения'}
          </button>
        )}
        {history.turns.map((turn, index) => (
          <ChatMessage
            key={turn.id}
            {...messageProps}
            turn={turn}
            active={index === history.turns.length - 1 && !pending}
          />
        ))}
        {pending && <PendingReply reply={pending} container={conversation} />}
      </div>
    </section>
  )
}
