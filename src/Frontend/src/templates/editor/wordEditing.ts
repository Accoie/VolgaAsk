import { findTextChange, readParagraphText, readWordText } from './wordText'
import type { WordEdit } from './wordTypes'

export function enableEditing(row: HTMLElement, text: string, change: (edit: WordEdit) => void) {
  row.contentEditable = 'true'
  row.spellcheck = false
  let previous = text
  row.onbeforeinput = (event) => {
    if (event.inputType !== 'insertParagraph' && event.inputType !== 'insertLineBreak') return
    event.preventDefault()
    insertPlainText(row, '\n')
  }
  row.onpaste = (event) => {
    event.preventDefault()
    const plain = event.clipboardData?.getData('text/plain')
    if (plain) insertPlainText(row, plain)
  }
  row.oninput = () => {
    const updated = readParagraphText(row)
    if (previous === updated) return
    change({ paragraph: Number(row.dataset.paragraph), ...findTextChange(previous, updated) })
    previous = updated
  }
}

function insertPlainText(row: HTMLElement, text: string) {
  const ownerDocument = row.ownerDocument
  const selection = ownerDocument.getSelection()
  if (!selection?.rangeCount) return
  const range = selection.getRangeAt(0)
  if (!row.contains(range.commonAncestorContainer)) return
  const content = ownerDocument.createDocumentFragment()
  for (const line of text.replaceAll('\r\n', '\n').replaceAll('\r', '\n').split('\n')) {
    if (content.childNodes.length) content.append(ownerDocument.createElement('br'))
    content.append(ownerDocument.createTextNode(line))
  }
  const caret = content.lastChild
  if (!caret) return
  range.deleteContents()
  range.insertNode(content)
  if (text.endsWith('\n')) ensureTrailingLine(row, caret)
  selection.collapse(caret, caret.textContent?.length ?? 0)
  row.dispatchEvent(new Event('input', { bubbles: true }))
}

function ensureTrailingLine(row: HTMLElement, caret: Node) {
  const suffix = row.ownerDocument.createRange()
  suffix.selectNodeContents(row)
  suffix.setStartAfter(caret)
  if (readWordText(suffix.cloneContents())) return
  // Последний BR в редактируемом абзаце служит местом для курсора.
  row.appendChild(row.ownerDocument.createElement('br'))
}
