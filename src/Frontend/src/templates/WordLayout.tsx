import { useEffect, useLayoutEffect, useRef } from 'react'
import { DocxViewer } from '../documents/DocxViewer'
import { rowText } from './editor/wordText'
import { readSelection, emptyParagraph } from './editor/wordSelection'
import { decorateFields, highlightField } from './editor/fieldDecoration'
import { enableEditing } from './editor/wordEditing'
import type { WordEdit, WordSelection } from './editor/wordTypes'
const paragraphBookmarkPrefix = 'va_edit_para_'
type Props = {
  file?: Blob
  blocks: string[]
  labels: Map<string, string>
  activeField: string
  configure: (key: string) => void
  select: (value?: WordSelection) => void
  change: (edit: WordEdit) => void
}

export function WordLayout({ file, blocks, labels, select, change, activeField, configure }: Props) {
  const rendered = useRef<HTMLElement>(null)
  const current = useRef({ blocks, labels, select, change, activeField, configure })
  useLayoutEffect(() => {
    current.current = { blocks, labels, select, change, activeField, configure }
  })
  function prepareEditing(body: HTMLElement) {
    rendered.current = body
    for (const bookmark of body.querySelectorAll<HTMLElement>(`[id^="${paragraphBookmarkPrefix}"]`)) {
      const row = bookmark.closest('p')
      if (!row) continue
      row.dataset.paragraph = bookmark.id.slice(paragraphBookmarkPrefix.length)
      decorateFields(row, current.current.labels)
      const text = current.current.blocks[Number(row.dataset.paragraph)]
      if (rowText(row) === text) enableEditing(row, text, (edit) => current.current.change(edit))
    }
    body.onpointerup = (event) => {
      const field = (event.target as HTMLElement)?.closest?.<HTMLElement>('[data-key]')
      if (field?.dataset.key && body.ownerDocument.getSelection()?.isCollapsed !== false) {
        current.current.configure(field.dataset.key)
        return
      }
      current.current.select(readSelection(body) ?? emptyParagraph(event.target, current.current.blocks))
    }
    highlightField(body, current.current.activeField)
    body.onkeyup = () => current.current.select(readSelection(body))
    body.oninput = () => current.current.select(readSelection(body))
  }

  useEffect(() => {
    for (const chip of rendered.current?.querySelectorAll<HTMLElement>('[data-marker]') ?? []) {
      const key = chip.dataset.key
      if (key) {
        const label = labels.get(key) || key
        if (chip.textContent !== label) chip.textContent = label
      }
    }
    if (rendered.current) highlightField(rendered.current, activeField)
  }, [labels, activeField])

  return <DocxViewer file={file} title="Макет шаблона DOCX" className="word-layout" onRender={prepareEditing} />
}
