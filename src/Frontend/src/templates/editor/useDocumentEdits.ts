import { useEffect, useMemo, useState } from 'react'
import { errorMessage } from '../../shared/http/errors'
import { loadLayout } from '../templateApi'
import type { EditorData } from '../templateTypes'
import type { WordEdit, WordSelection } from './wordTypes'
import { fieldKeys, paragraphs } from './documentEdits'

export type EditHistory = { history: WordEdit[]; cursor: number }

export function useDocumentEdits(initial: EditorData, saved: EditHistory | null, setError: (message: string) => void) {
  const [{ history, cursor }, setHistory] = useState<EditHistory>(saved ?? { history: [], cursor: 0 })
  const [layoutEdits, setLayoutEdits] = useState(() => history.slice(0, cursor))
  const [selection, select] = useState<WordSelection>()
  const edits = useMemo(() => history.slice(0, cursor), [history, cursor])
  const usedComponentKeys = useMemo(() => fieldKeys(paragraphs(initial.blocks, edits)), [initial.blocks, edits])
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
    setHistory((current) => ({ history: [...current.history.slice(0, current.cursor), edit], cursor: current.cursor + 1 }))
    setError('')
  }
  function restoreHistoryPosition(position: number, available: ReadonlyMap<string, string>) {
    const keys = fieldKeys(paragraphs(initial.blocks, history.slice(0, position)))
    if (Array.from(keys).some((key) => !available.has(key))) {
      setError('Эта версия черновика содержит удалённый компонент.')
      return
    }
    replaceLayout(history, position)
  }
  return {
    history,
    cursor,
    selection,
    select,
    edits,
    layout,
    usedComponentKeys,
    applyDocumentEdit,
    changeText,
    restoreHistoryPosition,
  }
}
function useWordLayout(initial: EditorData, layoutEdits: WordEdit[], setError: (message: string) => void) {
  const [layout, setLayout] = useState<{ file: Blob; blocks: string[] }>()
  useEffect(() => {
    const controller = new AbortController()
    setLayout(undefined)
    const changes = { title: initial.title, revision: initial.revision, edits: layoutEdits }
    loadLayout(initial.id, changes, controller.signal)
      .then((file) => {
        if (controller.signal.aborted) return
        setLayout({ file, blocks: paragraphs(initial.blocks, layoutEdits).map((block) => block.text) })
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(errorMessage(e))
      })
    return () => controller.abort()
  }, [layoutEdits, initial, setError])

  return layout
}
