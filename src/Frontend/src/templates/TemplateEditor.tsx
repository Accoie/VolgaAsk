import { fieldKeys, paragraphs } from './editor/documentEdits'
import { useLayoutEffect, useState } from 'react'
import { errorMessage } from '../shared/http/errors'
import { DocumentPreview } from '../documents/DocumentPreview'
import { readSession, writeSession } from '../shared/sessionState'
import { WordLayout } from './WordLayout'
import { FieldPanel } from './FieldPanel'
import type { EditorData } from './templateTypes'
import { useDocumentEdits, type EditHistory } from './editor/useDocumentEdits'
import { useFieldLibrary, type LibraryDraft } from './editor/useFieldLibrary'
import { previewTemplate, publishTemplate } from './templateApi'

type EditorProps = { initial: EditorData; storageKey: string; close: () => void }
type EditorDraft = EditHistory & LibraryDraft & { title: string }
type EditorState = ReturnType<typeof useEditor>

export default function TemplateEditor(props: EditorProps) {
  const editor = useEditor(props)
  const { document, library, busy } = editor
  const { selection, applyDocumentEdit, usedComponentKeys } = document
  const insert = selection ? (component: string) => applyDocumentEdit({ ...selection, text: '', component }) : undefined
  return (
    <main className="template-editor" aria-busy={busy}>
      <EditorHeading editor={editor} />
      <div className="editor-layout" inert={busy}>
        <EditorDocument document={document} library={library} initial={props.initial} busy={busy} />
        <FieldPanel
          library={library}
          sources={props.initial.profile_sources}
          usedComponentKeys={usedComponentKeys}
          insert={insert}
        />
      </div>
    </main>
  )
}

function useEditor({ initial, storageKey, close }: EditorProps) {
  const draftKey = `${storageKey}.draft.${initial.id}.${initial.revision}`
  const [saved] = useState(() => restoreDraft(draftKey, initial))
  const [title, setTitle] = useState(saved?.title ?? initial.title)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const document = useDocumentEdits(initial, saved, setError)
  const library = useFieldLibrary(initial, saved)
  const { history, cursor, edits } = document
  const { templateFieldOverrides, componentSearch, target, formValues } = library.draft
  const hasChanges = cursor > 0 || title !== initial.title || Object.keys(templateFieldOverrides).length > 0 || !!formValues
  useLayoutEffect(() => {
    writeSession<EditorDraft>(draftKey, {
      title,
      history,
      cursor,
      templateFieldOverrides,
      componentSearch,
      target,
      formValues,
    })
  }, [draftKey, title, history, cursor, templateFieldOverrides, componentSearch, target, formValues])
  function closeDraft() {
    writeSession(draftKey, null)
    close()
  }
  const changes = { title, revision: initial.revision, edits, fields: Object.values(templateFieldOverrides) }
  const canSubmit = !busy && !target && !library.pendingDeletion && !!title.trim()
  return {
    initial,
    document,
    library,
    title,
    setTitle,
    busy,
    setBusy,
    error,
    setError,
    hasChanges,
    canSubmit,
    changes,
    closeDraft,
  }
}

function EditorHeading({ editor }: { editor: EditorState }) {
  const { initial, changes, title, setTitle, busy, setBusy, error, setError, hasChanges, canSubmit, closeDraft } = editor
  const [preview, setPreview] = useState<Blob>()
  const [discard, setDiscard] = useState(false)
  async function submit(action: 'preview' | 'publish') {
    if (!canSubmit) return
    setBusy(true)
    setDiscard(false)
    setError('')
    try {
      if (action === 'preview') {
        setPreview(await previewTemplate(initial.id, changes))
        return
      }
      await publishTemplate(initial.id, changes)
      closeDraft()
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      {preview && <DocumentPreview file={preview} title={title} close={() => setPreview(undefined)} />}
      <HeadingActions {...{ canSubmit, busy, submit }} onBack={() => (hasChanges ? setDiscard(true) : closeDraft())} />
      {error && <p role="alert">{error}</p>}
      {discard && (
        <div className="actions" role="alert">
          Выйти без сохранения?
          <button onClick={closeDraft}>Выйти</button>
          <button onClick={() => setDiscard(false)}>Продолжить работу</button>
        </div>
      )}
      <label>
        Название шаблона
        <input disabled={busy} value={title} maxLength={500} onChange={(event) => setTitle(event.target.value)} />
      </label>
    </>
  )
}

function EditorDocument({
  document,
  library,
  initial,
  busy,
}: Pick<EditorState, 'document' | 'library' | 'initial' | 'busy'>) {
  const { layout, select, changeText } = document
  const { target } = library.draft
  function configure(key: string) {
    if (busy || target || !library.local.has(key)) return
    select(undefined)
    library.edit({ scope: 'template', key })
  }
  return (
    <section className="editor-document">
      <EditorToolbar {...{ document, library, initial, busy }} />
      <WordLayout
        file={layout?.file}
        blocks={layout?.blocks ?? []}
        labels={library.labels}
        select={select}
        change={(edit) => {
          if (!busy) changeText(edit)
        }}
        activeField={target?.scope === 'template' ? target.key : ''}
        configure={configure}
      />
    </section>
  )
}

type SavedDraft = EditorDraft & { configured?: LibraryDraft['templateFieldOverrides']; fieldForm?: string }

function restoreDraft(key: string, initial: EditorData): EditorDraft | null {
  const saved = readSession<SavedDraft | null>(key, null)
  if (!saved) return null
  const templateFieldOverrides = saved.templateFieldOverrides ?? saved.configured ?? {}
  const target = saved.target ?? legacyTarget(saved, initial)
  const available = target?.scope === 'new' || initial.library_components.some((field) => field.key === target?.key)
  if (!available) return { ...saved, templateFieldOverrides, target: undefined, formValues: undefined }
  return { ...saved, templateFieldOverrides, target }
}

function legacyTarget(saved: SavedDraft, initial: EditorData): LibraryDraft['target'] {
  if (!saved.fieldForm) return
  if (saved.fieldForm === 'new') return { scope: 'new' }
  const blocks = paragraphs(initial.blocks, saved.history.slice(0, saved.cursor))
  if (fieldKeys(blocks).has(saved.fieldForm) || saved.configured?.[saved.fieldForm]) {
    return { scope: 'template', key: saved.fieldForm }
  }
  return { scope: 'library', key: saved.fieldForm }
}

function EditorToolbar({
  document,
  library,
  initial,
  busy,
}: Pick<EditorState, 'document' | 'library' | 'initial' | 'busy'>) {
  const { history, cursor, selection, restoreHistoryPosition, applyDocumentEdit } = document
  return (
    <div className="editor-toolbar">
      <button
        disabled={busy || !cursor}
        aria-label="Отменить правку"
        title="Отменить правку"
        onClick={() => restoreHistoryPosition(cursor - 1, library.labels)}
      >
        ↶
      </button>
      <button
        disabled={busy || cursor === history.length}
        aria-label="Повторить правку"
        title="Повторить правку"
        onClick={() => restoreHistoryPosition(cursor + 1, library.labels)}
      >
        ↷
      </button>
      <button
        disabled={busy || !selection}
        onClick={() => selection && applyDocumentEdit({ ...selection, text: '', deleteParagraph: true })}
      >
        Удалить абзац
      </button>
      <a href={`/api/templates/${initial.id}/source`} download={initial.filename}>
        Скачать оригинал
      </a>
    </div>
  )
}

function HeadingActions({
  canSubmit,
  busy,
  submit,
  onBack,
}: {
  canSubmit: boolean
  busy: boolean
  submit: (action: 'preview' | 'publish') => Promise<void>
  onBack: () => void
}) {
  return (
    <div className="editor-heading">
      <button className="back-button" disabled={busy} onClick={onBack}>
        К шаблонам
      </button>
      <h1>Редактор шаблона</h1>
      <div className="actions">
        <button disabled={!canSubmit} onClick={() => submit('preview')}>
          Предпросмотр
        </button>
        <button className="primary" disabled={!canSubmit} onClick={() => submit('publish')}>
          Опубликовать
        </button>
      </div>
    </div>
  )
}
