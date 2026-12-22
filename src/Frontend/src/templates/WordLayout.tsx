import { useEffect, useLayoutEffect, useRef } from 'react'
import { DocxViewer } from '../documents/DocxViewer'
import { readParagraphText } from './editor/wordText'
import { readWordSelection, findEmptyParagraphSelection } from './editor/wordSelection'
import { decorateFields, highlightField } from './editor/fieldDecoration'
import { enableEditing } from './editor/wordEditing'
import type { WordEdit, WordSelection } from './editor/wordTypes'
const paragraphBookmarkPrefix = 'va_edit_para_'
type WordLayoutProps = {
  file?: Blob
  blocks: string[]
  labels: Map<string, string>
  activeField: string
  onConfigureField: (key: string) => void
  onSelect: (value?: WordSelection) => void
  onChange: (edit: WordEdit) => void
}

export function WordLayout({
  file,
  blocks,
  labels,
  onSelect,
  onChange,
  activeField,
  onConfigureField,
}: WordLayoutProps) {
  const renderedDocumentRef = useRef<HTMLElement>(null)
  const editorRef = useRef({ blocks, labels, onSelect, onChange, activeField, onConfigureField })
  useLayoutEffect(() => {
    editorRef.current = { blocks, labels, onSelect, onChange, activeField, onConfigureField }
  })
  function prepareDocumentEditing(body: HTMLElement) {
    renderedDocumentRef.current = body
    for (const bookmark of body.querySelectorAll<HTMLElement>(`[id^="${paragraphBookmarkPrefix}"]`)) {
      const row = bookmark.closest('p')
      if (!row) continue
      row.dataset.paragraph = bookmark.id.slice(paragraphBookmarkPrefix.length)
      decorateFields(row, editorRef.current.labels)
      const text = editorRef.current.blocks[Number(row.dataset.paragraph)]
      if (readParagraphText(row) === text) enableEditing(row, text, (edit) => editorRef.current.onChange(edit))
    }
    body.onpointerup = (event) => {
      const field = (event.target as HTMLElement)?.closest?.<HTMLElement>('[data-key]')
      if (field?.dataset.key && body.ownerDocument.getSelection()?.isCollapsed !== false) {
        editorRef.current.onConfigureField(field.dataset.key)
        return
      }
      editorRef.current.onSelect(
        readWordSelection(body) ?? findEmptyParagraphSelection(event.target, editorRef.current.blocks)
      )
    }
    highlightField(body, editorRef.current.activeField)
    body.onkeyup = () => editorRef.current.onSelect(readWordSelection(body))
    body.oninput = () => editorRef.current.onSelect(readWordSelection(body))
  }

  useEffect(() => {
    for (const chip of renderedDocumentRef.current?.querySelectorAll<HTMLElement>('[data-marker]') ?? []) {
      const key = chip.dataset.key
      if (key) {
        const label = labels.get(key) || key
        if (chip.textContent !== label) chip.textContent = label
      }
    }
    if (renderedDocumentRef.current) highlightField(renderedDocumentRef.current, activeField)
  }, [labels, activeField])

  return <DocxViewer file={file} title="Макет шаблона DOCX" className="word-layout" onRender={prepareDocumentEditing} />
}
