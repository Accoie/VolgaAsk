import { useEffect, useMemo, useState } from 'react'
import { errorMessage } from '../../shared/http/errors'
import { loadTemplateLayout } from '../templateApi'
import type { TemplateEditorData } from '../templateTypes'
import type { WordEdit, WordSelection } from './wordTypes'
import { collectFieldKeys, applyParagraphEdits } from './documentEdits'

export type DocumentEditHistory = { history: WordEdit[]; cursor: number }

export function useDocumentEdits(
  initial: TemplateEditorData,
  saved: DocumentEditHistory | null,
  setError: (message: string) => void
) {
  const [{ history, cursor }, setHistory] = useState<DocumentEditHistory>(saved ?? { history: [], cursor: 0 })
  const [layoutEdits, setLayoutEdits] = useState(() => history.slice(0, cursor))
  const [selection, select] = useState<WordSelection>()
  const edits = useMemo(() => history.slice(0, cursor), [history, cursor])
  const usedComponentKeys = useComponentKeys(initial, edits)
  const layout = useWordLayout(initial, layoutEdits, setError)

  function replaceLayout(next: WordEdit[], position: number) {
    setHistory({ history: next, cursor: position })
    setLayoutEdits(next.slice(0, position))
    select(undefined)
    setError('')
  }
  function applyDocumentEdit(edit: WordEdit) {
    const next = [...edits, edit]
    replaceLayout(next, next.length)
  }
  function changeText(edit: WordEdit) {
    setHistory((current) => ({
      history: [...current.history.slice(0, current.cursor), edit],
      cursor: current.cursor + 1,
    }))
    setError('')
  }
  function restoreHistoryPosition(position: number, available: ReadonlyMap<string, string>) {
    const keys = collectFieldKeys(applyParagraphEdits(initial.blocks, history.slice(0, position)))
    if (Array.from(keys).some((key) => !available.has(key))) {
      setError('Эта версия черновика содержит удалённый компонент.')
      return
    }
    replaceLayout(history, position)
  }
  return {
    history, cursor, selection, select, edits, layout, usedComponentKeys,
    applyDocumentEdit,
    changeText,
    restoreHistoryPosition,
  }
}
function useWordLayout(initial: TemplateEditorData, layoutEdits: WordEdit[], setError: (message: string) => void) {
  const [layout, setLayout] = useState<{ file: Blob; blocks: string[]; edits: WordEdit[]; template: TemplateEditorData }>()
  useEffect(() => {
    const controller = new AbortController()
    const changes = { title: initial.title, revision: initial.revision, edits: layoutEdits }
    loadTemplateLayout(initial.id, changes, controller.signal)
      .then((file) => {
        if (controller.signal.aborted) return
        const blocks = applyParagraphEdits(initial.blocks, layoutEdits).map((block) => block.text)
        setLayout({ file, blocks, edits: layoutEdits, template: initial })
      })
      .catch((event) => {
        if (!controller.signal.aborted) setError(errorMessage(event))
      })
    return () => controller.abort()
  }, [layoutEdits, initial, setError])

  if (layout?.template === initial && layout.edits === layoutEdits) return layout
}

function useComponentKeys(initial: TemplateEditorData, edits: WordEdit[]) {
  return useMemo(
    () => collectFieldKeys(applyParagraphEdits(initial.blocks, edits)),
    [initial.blocks, edits]
  )
}
