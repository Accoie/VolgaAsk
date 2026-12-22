import { createObservable, useObservable } from '../shared/observable'
import { useState } from 'react'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import type { ComposerMode, SendMessage } from './chatCommands'
import { type Turn } from './chatTypes'

const modes = [
  { value: 'auto', label: 'Авто', icon: 'auto' },
  { value: 'question', label: 'Вопрос', icon: 'help' },
  { value: 'document', label: 'Документ', icon: 'doc' },
] as const

const maxMessageLength = 4000

export function useChatComposer(initial: { text: string; mode: ComposerMode } | undefined) {
  const [draft] = useState(() => createObservable(initial?.text ?? ''))
  const [mode, setMode] = useState<ComposerMode>(initial?.mode ?? 'auto')
  const [revision, setRevision] = useState<Turn | null>(null)

  function resetComposer() {
    draft.set('')
    setMode('auto')
    setRevision(null)
  }

  return { draft, mode, setMode, revision, setRevision, resetComposer }
}

type ChatComposerProps = {
  state: ReturnType<typeof useChatComposer>
  busy: boolean
  error: string
  send: SendMessage
}

function getComposerPlaceholder(revision: Turn | null) {
  if (revision) return 'Что нужно исправить в документе?'
  return 'Напишите сообщение…'
}

export function ChatComposer({ state, busy, error, send }: ChatComposerProps) {
  const { revision, mode } = state
  const draft = useObservable(state.draft)
  return (
    <div className="compose-area">
      <div className="compose">
        {error && <p role="alert">{error}</p>}
        <form
          onSubmit={(event) => {
            event.preventDefault()
            void send({ kind: 'message', text: draft, mode, reviseFile: revision?.fileId })
          }}
        >
          {revision && <small>Доработка · {revision.documentTitle}</small>}
          <textarea
            aria-label="Сообщение"
            value={draft}
            maxLength={maxMessageLength}
            placeholder={getComposerPlaceholder(revision)}
            rows={2}
            onChange={(event) => state.draft.set(event.target.value)}
            onKeyDown={(event) => {
              if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
              event.preventDefault()
              event.currentTarget.form?.requestSubmit()
            }}
          />
          <div className="compose-controls">
            <ComposerModeButtons state={state} busy={busy} />
            <button className="send" disabled={busy || !draft.trim()} aria-label="Отправить сообщение">
              <span>Отправить</span>
              <Icon name="arrow" />
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

function ComposerModeButtons({ state, busy }: Omit<ChatComposerProps, 'error' | 'send'>) {
  const { mode, setRevision, setMode } = state
  return (
    <div className="mode-buttons" role="group" aria-label="Режим сообщения">
      {modes.map(({ value, label, icon }) => (
        <button
          type="button"
          key={value}
          disabled={busy}
          title={label}
          aria-label={label}
          aria-pressed={mode === value}
          onClick={() => {
            setMode(value)
            setRevision(null)
          }}
        >
          <Icon name={icon} />
          {mode === value && label}
        </button>
      ))}
    </div>
  )
}
