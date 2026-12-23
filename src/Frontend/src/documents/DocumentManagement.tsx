import { DetailSkeleton } from '../shared/Skeletons'
import { buildEditorPath as getEditorPath } from '../templates/templateApi'
import { useResource } from '../shared/useResource'
import { lazy, Suspense } from 'react'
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
  const editorPath = editorId ? getEditorPath(editorId) : null
  const { value: current, error: restoreError, reload } = useResource<TemplateEditorData>(editorPath)
  function closeEditor() {
    setEditorId('')
  }
  if (current)
    return (
      <Suspense
        fallback={
          <main className="management">
            <DetailSkeleton editor />
          </main>
        }
      >
        <TemplateEditor key={current.id} initial={current} storageKey={storageKey} onClose={closeEditor} />
      </Suspense>
    )
  if (editorId)
    return <RestoreTemplateEditor restoreError={restoreError} onReload={reload} onCloseEditor={closeEditor} />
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
      {section === 'templates' && <TemplateLibrary storageKey={storageKey} onEditTemplate={setEditorId} />}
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
        <DetailSkeleton editor />
      )}
      <button className="back-button" onClick={onCloseEditor}>
        К шаблонам
      </button>
    </main>
  )
}
