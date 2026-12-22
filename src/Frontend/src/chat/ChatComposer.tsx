import { createObservable, useObservable } from '../shared/observable'
import { useState, type RefObject } from 'react'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import type { ComposerMode, SendMessage } from './chatCommands'
import { type Turn } from './chatTypes'

const modes = [
  { value: 'auto', label: 'Авто', icon: 'auto' },
  { value: 'question', label: 'Вопрос', icon: 'help' },
  { value: 'document', label: 'Документ', icon: 'doc' },
] as const

const maxMessageLength = 4000

export function useComposer(initial: { text: string; mode: ComposerMode } | undefined) {
  const [draft] = useState(() => createObservable(initial?.text ?? ''))
  const [mode, setMode] = useState<ComposerMode>(initial?.mode ?? 'auto')
  const [revision, setRevision] = useState<Turn | null>(null)

  function reset() {
    draft.set('')
    setMode('auto')
    setRevision(null)
  }

  return { draft, mode, setMode, revision, setRevision, reset }
}

type ComposerProps = {
  state: ReturnType<typeof useComposer>
  composer: RefObject<HTMLTextAreaElement | null>
  busy: boolean
  error: string
  send: SendMessage
}

function placeholder(revision: Turn | null) {
  if (revision) return 'Что нужно исправить в документе?'
  return 'Напишите сообщение…'
}

export function ChatComposer({ state, composer, busy, error, send }: ComposerProps) {
  const { revision, mode } = state
  const draft = useObservable(state.draft)
  return (
    <div className="compose-area">
      <div className="compose">
        {error && <p role="alert">{error}</p>}
        <form
          onSubmit={(e) => {
            e.preventDefault()
            void send({ kind: 'message', text: draft, mode, reviseFile: revision?.fileId })
          }}
        >
          {revision && <small>Доработка · {revision.documentTitle}</small>}
          <textarea
            ref={composer}
            aria-label="Сообщение"
            value={draft}
            maxLength={maxMessageLength}
            placeholder={placeholder(revision)}
            rows={2}
            onChange={(e) => state.draft.set(e.target.value)}
            onKeyDown={(event) => {
              if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
              event.preventDefault()
              event.currentTarget.form?.requestSubmit()
            }}
          />
          <div className="compose-controls">
            <ModeButtons state={state} composer={composer} busy={busy} />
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

function ModeButtons({ state, composer, busy }: Omit<ComposerProps, 'error' | 'send'>) {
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
            composer.current?.focus()
          }}
        >
          <Icon name={icon} />
          {mode === value && label}
        </button>
      ))}
    </div>
  )
}
