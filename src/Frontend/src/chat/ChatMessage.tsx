import { TemplateCatalog } from './TemplateCatalog'
import { intentActions } from './suggestions'
import { type ChatOption, type ChatSource, type Turn } from './chatTypes'
import { cancellationLabels, confirmLabel, type SendMessage } from './chatCommands'
import { DocumentCard } from './DocumentCard'
import { MarkdownText } from './MarkdownText'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'

type ChatMessageProps = {
  activeFileId?: string
  chatId: string
  turn: Turn
  busy: boolean
  active: boolean
  revising: boolean
  send: SendMessage
  onRevise: (turn: Turn) => void
}

export function ChatMessage({ activeFileId, chatId, turn, busy, active, revising, send, onRevise }: ChatMessageProps) {
  return (
    <article>
      <div className="question">{turn.question}</div>
      <div className="answer">
        {turn.answer && <MarkdownText text={turn.answer} />}
        {turn.id && turn.sources?.length ? (
          <AnswerSources chatId={chatId} turnId={turn.id} sources={turn.sources} />
        ) : null}
        {active && <AnswerActions turn={turn} revising={revising} busy={busy} send={send} />}

        {turn.fileId && (
          <DocumentCard
            key={turn.fileId}
            chatId={chatId}
            turn={turn}
            busy={busy}
            canRevise={turn.fileId === activeFileId}
            onRevise={() => onRevise(turn)}
          />
        )}
      </div>
    </article>
  )
}

function getOptionLabel(option: ChatOption, index: number, options: ChatOption[]) {
  if (!option.templateId) return option.label
  const matching = options.filter((other) => other.label === option.label)
  if (matching.length === 1) return option.label
  const description = option.description
  const unique = matching.filter((other) => other.description === description).length === 1
  if (unique && description && description !== option.label) return option.label + ' · ' + description
  return option.label + ' · Вариант ' + (index + 1)
}

function CancellationChoices({ busy, send }: Pick<ChatMessageProps, 'busy' | 'send'>) {
  return (
    <div className="actions intent-choices cancellation-choices" role="group" aria-label="Подтверждение отмены">
      <button
        type="button"
        className="primary"
        disabled={busy}
        onClick={() => void send({ kind: 'cancellation', mode: 'keepDraft' })}
      >
        {cancellationLabels.keepDraft}
      </button>
      <button
        type="button"
        className="cancel-document"
        disabled={busy}
        onClick={() => void send({ kind: 'cancellation', mode: 'confirmCancellation' })}
      >
        {cancellationLabels.confirmCancellation}
      </button>
    </div>
  )
}

function AnswerActions({ turn, busy, revising, send }: Pick<ChatMessageProps, 'turn' | 'busy' | 'revising' | 'send'>) {
  if (revising) return null
  if (turn.awaitingCancellation) return <CancellationChoices busy={busy} send={send} />
  if (turn.showTemplateCatalog) return <TemplateCatalog send={send} busy={busy} />
  return (
    <>
      {turn.awaitingConfirmation && (
        <div className="actions intent-choices">
          <button type="button" disabled={busy} onClick={() => void send({ kind: 'confirm' })}>
            {confirmLabel}
          </button>
        </div>
      )}
      {!!turn.options?.length && (
        <div className="actions intent-choices" role="group" aria-label="Варианты ответа">
          {turn.options.map((option, index, options) => (
            <button
              key={option.templateId ?? option.label}
              type="button"
              disabled={busy}
              onClick={() => void send({ kind: 'select', option })}
            >
              {getOptionLabel(option, index, options)}
            </button>
          ))}
        </div>
      )}
      {turn.awaitingIntent && (
        <div className="actions intent-choices" role="group" aria-label="Уточнение сценария">
          {intentActions.map(({ label, mode }) => (
            <button key={mode} type="button" disabled={busy} onClick={() => void send({ kind: 'intent', choice: mode })}>
              {label}
            </button>
          ))}
        </div>
      )}
    </>
  )
}

function AnswerSources({ chatId, turnId, sources }: { chatId: string; turnId: number; sources: ChatSource[] }) {
  const base = `/api/chats/${chatId}/files/sources/${turnId}`
  return (
    <details className="answer-sources">
      <summary>
        <Icon name="doc" />
        Источники · {sources.length}
        <Icon name="next" />
      </summary>
      <ul>
        {sources.map(({ documentId, title, pages }, index) => {
          const pdf = documentId && `${base}/${documentId}`
          return (
            <li key={documentId ?? index}>
              {pdf ? (
                <a href={pdf} target="_blank" rel="noopener noreferrer">
                  {title}
                </a>
              ) : (
                title
              )}
              {!!pages.length && (
                <span>
                  стр.{' '}
                  {pdf
                    ? pages.map((page) => (
                        <a
                          key={page}
                          href={`${pdf}#page=${page}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          aria-label={`${title}, страница ${page}, открыть PDF в новой вкладке`}
                        >
                          {page}
                        </a>
                      ))
                    : pages.join(', ')}
                </span>
              )}
            </li>
          )
        })}
      </ul>
    </details>
  )
}
