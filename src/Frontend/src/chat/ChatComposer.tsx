import { useState, type RefObject } from 'react'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import type { ComposerMode, SendMessage } from './chatStream'
import type { Turn } from '../shared/api'

const modes = [
  { value: 'auto', label: 'Авто', icon: 'auto' },
  { value: 'question', label: 'Вопрос', icon: 'help' },
  { value: 'document', label: 'Документ', icon: 'doc' },
] as const

const maxMessageLength = 4000

export function useComposer(initial: { text: string; mode: ComposerMode } | undefined) {
  const [draft, setDraft] = useState(initial?.text ?? '')
  const [mode, setMode] = useState<ComposerMode>(initial?.mode ?? 'auto')
  const [revision, setRevision] = useState<Turn | null>(null)

  function reset() {
    setDraft('')
    setMode('auto')
    setRevision(null)
  }

  return { draft, setDraft, mode, setMode, revision, setRevision, reset }
}

type ComposerProps = {
  state: ReturnType<typeof useComposer>
  composer: RefObject<HTMLTextAreaElement | null>
  busy: boolean
  welcome: boolean
  error: string
  send: SendMessage
}

function placeholder(revision: Turn | null, welcome: boolean) {
  if (revision) return 'Что нужно исправить в документе?'
  if (welcome) return 'Например, как получить социальную стипендию?'
  return 'Напишите сообщение…'
}

export function ChatComposer({ state, composer, busy, welcome, error, send }: ComposerProps) {
  const { draft, setDraft, revision, setRevision, mode, setMode } = state
  return <div className="compose-area"><div className="compose">{error && <p role="alert">{error}</p>}
    <form onSubmit={e => { e.preventDefault(); void send(draft.trim()) }}>
      {revision && <small>Доработка · {revision.documentTitle}</small>}
      <textarea ref={composer} aria-label="Сообщение" value={draft} maxLength={maxMessageLength}
        placeholder={placeholder(revision, welcome)} rows={2}
        onChange={e => setDraft(e.target.value)} onKeyDown={event => {
          if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
          event.preventDefault()
          event.currentTarget.form?.requestSubmit()
        }} />
      <div className="compose-controls">
        <div className="mode-buttons" role="group" aria-label="Режим сообщения">
          {modes.map(({ value, label, icon }) => <button type="button" key={value} disabled={busy}
            title={label} aria-label={label} aria-pressed={mode === value}
            onClick={() => { setMode(value); setRevision(null); composer.current?.focus() }}><Icon name={icon} />{mode === value && label}</button>)}
        </div>
        <button className="send" disabled={busy || !draft.trim()} aria-label="Отправить сообщение">
          <span>Отправить</span><Icon name="arrow" />
        </button>
      </div>
    </form></div></div>
}
