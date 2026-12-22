import { buildEditorPath as getEditorPath } from '../templates/templateApi'
import { useResource } from '../shared/useResource'
import { lazy, useState } from 'react'
import { TemplateLibrary } from '../templates/TemplateLibrary'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import { KnowledgeBase } from './KnowledgeBase'
import type { TemplateEditorData } from '../templates/templateTypes'
import { useSessionState } from '../shared/sessionState'
import '../templates.css'

const TemplateEditor = lazy(() => import('../templates/TemplateEditor'))

export default function DocumentManagement({ storageKey }: { storageKey: string }) {
  const [section, setSection] = useSessionState<'kb' | 'templates'>(storageKey + '.section', 'kb')
  const [editorId, setEditorId] = useSessionState(storageKey + '.editor', '')
  const [editor, setEditor] = useState<TemplateEditorData>()
  const editorPath = editorId && !editor ? getEditorPath(editorId) : null
  const { value: restored, error: restoreError, reload } = useResource<TemplateEditorData>(editorPath)
  const current = editor ?? restored
  function closeEditor() {
    setEditorId('')
    setEditor(undefined)
  }
  if (current) return <TemplateEditor key={current.id} initial={current} storageKey={storageKey} onClose={closeEditor} />
  if (editorId) return <RestoreTemplateEditor restoreError={restoreError} onReload={reload} onCloseEditor={closeEditor} />
  return (
    <main className="management document-workspace">
      <div className="management-heading">
        <h1>Управление документами</h1>
        <div className="management-tabs" role="group" aria-label="Раздел документов">
          <button aria-pressed={section === 'kb'} onClick={() => setSection('kb')}>
            <Icon name="folder" />
            База знаний
          </button>
          <button aria-pressed={section === 'templates'} onClick={() => setSection('templates')}>
            <Icon name="doc" />
            Шаблоны
          </button>
        </div>
      </div>
      {section !== 'templates' && <KnowledgeBase storageKey={storageKey} />}
      {section === 'templates' && (
        <TemplateLibrary
          storageKey={storageKey}
          onEditTemplate={(templateEditorData) => {
            setEditor(templateEditorData)
            setEditorId(templateEditorData.id)
          }}
        />
      )}
    </main>
  )
}

function RestoreTemplateEditor({
  restoreError,
  onReload,
  onCloseEditor,
}: {
  restoreError: string
  onReload: () => void
  onCloseEditor: () => void
}) {
  return (
    <main className="management">
      {restoreError ? (
        <>
          <p role="alert">{restoreError}</p>
          <button onClick={onReload}>Повторить</button>
        </>
      ) : (
        <p role="status">Загрузка редактора…</p>
      )}
      <button className="back-button" onClick={onCloseEditor}>
        К шаблонам
      </button>
    </main>
  )
}
