import { characterCount, wordText, rowText } from './wordText'
import type { WordSelection } from './wordTypes'

function readRange(row: HTMLElement, range: Range): WordSelection {
  const size = characterCount(rowText(row))
  const measure = (container: Node, offset: number, end: boolean) => {
    const element = container.nodeType === Node.ELEMENT_NODE ? (container as HTMLElement) : container.parentElement
    const chip = element?.closest<HTMLElement>('[data-marker]')
    const prefix = row.ownerDocument.createRange()
    prefix.selectNodeContents(row)
    if (chip) end ? prefix.setEndAfter(chip) : prefix.setEndBefore(chip)
    else prefix.setEnd(container, offset)
    return Math.min(size, characterCount(wordText(prefix.cloneContents())))
  }
  const start = measure(range.startContainer, range.startOffset, false)
  const end = measure(range.endContainer, range.endOffset, !range.collapsed)
  return { paragraph: Number(row.dataset.paragraph), start, end }
}

export function readSelection(body: HTMLElement) {
  const selection = body.ownerDocument.getSelection()
  if (!selection?.rangeCount) return
  const range = selection.getRangeAt(0)
  const parent = (node: Node) => (node.nodeType === Node.ELEMENT_NODE ? (node as HTMLElement) : node.parentElement)
  const row = parent(range.startContainer)?.closest<HTMLElement>('p[data-paragraph]')
  if (!row?.isContentEditable || row !== parent(range.endContainer)?.closest('p[data-paragraph]')) return
  return readRange(row, range)
}

export function emptyParagraph(target: EventTarget | null, blocks: string[]) {
  const row = (target as HTMLElement | null)?.closest?.<HTMLElement>('p[data-paragraph]')
  if (!row) return
  const paragraph = Number(row.dataset.paragraph)
  if (blocks[paragraph] === '') return { paragraph, start: 0, end: 0 }
}
