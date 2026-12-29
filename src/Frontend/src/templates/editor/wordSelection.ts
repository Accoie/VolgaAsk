import { countCharacters, readWordText, readParagraphText } from './wordText'
import type { WordSelection } from './wordTypes'

function readParagraphRange(row: HTMLElement, range: Range): WordSelection {
  const size = countCharacters(readParagraphText(row))
  const measureTextOffset = (container: Node, offset: number, end: boolean) => {
    const element = container.nodeType === Node.ELEMENT_NODE ? (container as HTMLElement) : container.parentElement
    const chip = element?.closest<HTMLElement>('[data-marker]')
    const prefix = row.ownerDocument.createRange()
    prefix.selectNodeContents(row)
    if (chip && end) prefix.setEndAfter(chip)
    else if (chip) prefix.setEndBefore(chip)
    else prefix.setEnd(container, offset)
    return Math.min(size, countCharacters(readWordText(prefix.cloneContents())))
  }
  const start = measureTextOffset(range.startContainer, range.startOffset, false)
  const end = measureTextOffset(range.endContainer, range.endOffset, !range.collapsed)
  return { paragraph: Number(row.dataset.paragraph), start, end }
}

export function readWordSelection(body: HTMLElement) {
  const selection = body.ownerDocument.getSelection()
  if (!selection?.rangeCount) return
  const range = selection.getRangeAt(0)
  const getParentElement = (node: Node) =>
    node.nodeType === Node.ELEMENT_NODE ? (node as HTMLElement) : node.parentElement
  const row = getParentElement(range.startContainer)?.closest<HTMLElement>('p[data-paragraph]')
  if (!row?.isContentEditable || row !== getParentElement(range.endContainer)?.closest('p[data-paragraph]')) return
  return readParagraphRange(row, range)
}

export function findEmptyParagraphSelection(target: EventTarget | null, blocks: string[]) {
  const row = (target as HTMLElement | null)?.closest?.<HTMLElement>('p[data-paragraph]')
  if (!row) return
  const paragraph = Number(row.dataset.paragraph)
  if (blocks[paragraph] === '') return { paragraph, start: 0, end: 0 }
}
