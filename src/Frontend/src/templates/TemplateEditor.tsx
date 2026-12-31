import { useInvalidateResources } from '../shared/queryClient'
import { collectFieldKeys, applyParagraphEdits } from './editor/documentEdits'
import { useLayoutEffect, useState } from 'react'
import { errorMessage } from '../shared/http/errors'
import { DocumentPreview } from '../documents/DocumentPreview'
import { readSession, writeSession } from '../shared/sessionState'
import { WordLayout } from './WordLayout'
import { FieldPanel } from './FieldPanel'
import type { TemplateEditorData } from './templateTypes'
import { useDocumentEdits, type DocumentEditHistory } from './editor/useDocumentEdits'
import { useFieldLibrary, type LibraryDraft } from './editor/useFieldLibrary'
import { previewTemplate, publishTemplate } from './templateApi'

type TemplateEditorProps = { initial: TemplateEditorData; storageKey: string; onClose: () => void }
type EditorDraft = DocumentEditHistory & LibraryDraft & { title: string }
type TemplateEditorState = ReturnType<typeof useTemplateEditor>

export default function TemplateEditor(props: TemplateEditorProps) {
  const editor = useTemplateEditor(props)
  const { document, library, busy } = editor
  const { selection, applyDocumentEdit, usedComponentKeys } = document
  const insert = selection ? (component: string) => applyDocumentEdit({ ...selection, text: '', component }) : undefined
  return (
    <main className="template-editor" aria-busy={busy}>
      <EditorHeading editor={editor} />
      <div className="editor-layout" inert={busy}>
        {(!editor.error || document.layout) && (
          <EditorDocument document={document} library={library} initial={props.initial} busy={busy} />
        )}
        <FieldPanel
          library={library}
          sources={props.initial.profile_sources}
          usedComponentKeys={usedComponentKeys}
          onInsertField={insert}
        />
      </div>
    </main>
  )
}

function useTemplateEditor({ initial, storageKey, onClose }: TemplateEditorProps) {
  const draftKey = `${storageKey}.draft.${initial.id}.${initial.revision}`
  const [saved] = useState(() => restoreTemplateDraft(draftKey, initial))
  const [title, setTitle] = useState(saved?.title ?? initial.title)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const document = useDocumentEdits(initial, saved, setError)
  const library = useFieldLibrary(initial, saved)
  const { history, cursor, edits } = document
  const { templateFieldOverrides, componentSearch, target, formValues, otherScopeValues } = library.draft
  const hasChanges =
    cursor > 0 ||
    title !== initial.title ||
    Object.keys(templateFieldOverrides).length > 0 ||
    !!formValues ||
    !!otherScopeValues
  useLayoutEffect(() => {
    writeSession<EditorDraft>(draftKey, {
      title,
      history,
      cursor,
      templateFieldOverrides,
      componentSearch,
      target,
      formValues,
      otherScopeValues,
    })
  }, [draftKey, title, history, cursor, templateFieldOverrides, componentSearch, target, formValues, otherScopeValues])
  function closeDraft() {
    writeSession(draftKey, null)
    onClose()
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

function EditorHeading({ editor }: { editor: TemplateEditorState }) {
  const invalidate = useInvalidateResources()
  const { initial, changes, title, setTitle, busy, setBusy, error, setError, hasChanges, canSubmit, closeDraft } =
    editor
  const [preview, setPreview] = useState<Blob>()
  const [discard, setDiscard] = useState(false)
  async function previewOrPublishTemplate(action: 'preview' | 'publish') {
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
      invalidate('templates', 'suggestions')
      closeDraft()
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      {preview && <DocumentPreview file={preview} title={title} onClose={() => setPreview(undefined)} />}
      <HeadingActions
        canSubmit={canSubmit}
        busy={busy}
        onSubmitTemplate={previewOrPublishTemplate}
        onBack={() => (hasChanges ? setDiscard(true) : closeDraft())}
      />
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
}: Pick<TemplateEditorState, 'document' | 'library' | 'initial' | 'busy'>) {
  const { layout, select, changeText } = document
  const { target } = library.draft
  function configureField(key: string) {
    if (busy || target || !library.local.has(key)) return
    select(undefined)
    library.selectFieldTarget({ scope: 'template', key })
  }
  return (
    <section className="editor-document">
      <EditorToolbar {...{ document, library, initial, busy }} />
      <WordLayout
        file={layout?.file}
        blocks={layout?.blocks ?? []}
        labels={library.labels}
        onSelect={select}
        onChange={(edit) => {
          if (!busy) changeText(edit)
        }}
        activeField={target?.scope === 'template' ? target.key : ''}
        onConfigureField={configureField}
      />
    </section>
  )
}

type SavedTemplateDraft = EditorDraft & { configured?: LibraryDraft['templateFieldOverrides']; fieldForm?: string }

function restoreTemplateDraft(key: string, initial: TemplateEditorData): EditorDraft | null {
  const saved = readSession<SavedTemplateDraft | null>(key, null)
  if (!saved) return null
  const templateFieldOverrides = saved.templateFieldOverrides ?? saved.configured ?? {}
  const target = saved.target ?? resolveLegacyFieldTarget(saved, initial)
  const available = target?.scope === 'new' || initial.library_components.some((field) => field.key === target?.key)
  if (!available)
    return { ...saved, templateFieldOverrides, target: undefined, formValues: undefined, otherScopeValues: undefined }
  return { ...saved, templateFieldOverrides, target }
}

function resolveLegacyFieldTarget(saved: SavedTemplateDraft, initial: TemplateEditorData): LibraryDraft['target'] {
  if (!saved.fieldForm) return
  if (saved.fieldForm === 'new') return { scope: 'new' }
  const blocks = applyParagraphEdits(initial.blocks, saved.history.slice(0, saved.cursor))
  if (collectFieldKeys(blocks).has(saved.fieldForm) || saved.configured?.[saved.fieldForm]) {
    return { scope: 'template', key: saved.fieldForm }
  }
  return { scope: 'library', key: saved.fieldForm }
}

function EditorToolbar({
  document,
  library,
  initial,
  busy,
}: Pick<TemplateEditorState, 'document' | 'library' | 'initial' | 'busy'>) {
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
  onSubmitTemplate,
  onBack,
}: {
  canSubmit: boolean
  busy: boolean
  onSubmitTemplate: (action: 'preview' | 'publish') => Promise<void>
  onBack: () => void
}) {
  return (
    <div className="editor-heading">
      <button className="back-button" disabled={busy} onClick={onBack}>
        К шаблонам
      </button>
      <h1>Редактор шаблона</h1>
      <div className="actions">
        <button disabled={!canSubmit} onClick={() => void onSubmitTemplate('preview')}>
          Предпросмотр
        </button>
        <button className="primary" disabled={!canSubmit} onClick={() => void onSubmitTemplate('publish')}>
          Опубликовать
        </button>
      </div>
    </div>
  )
}
