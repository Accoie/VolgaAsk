import { fieldMarker } from '../fieldMarker'
import { readParagraphText } from './wordText'

export function decorateFields(row: HTMLElement, labels: Map<string, string>) {
  const ownerDocument = row.ownerDocument
  const visible = readParagraphText(row)
  const nodes = collectTextNodes(row, visible)
  for (const match of Array.from(visible.matchAll(fieldMarker)).reverse()) {
    const start = match.index
    const end = start + match[0].length
    const key = match[1]
    if (!key) continue
    const first = nodes.find((part) => part.start <= start && part.end > start)
    const last = nodes.find((part) => part.start < end && part.end >= end)
    if (!first || !last) continue
    const range = ownerDocument.createRange()
    range.setStart(first.node, start - first.start)
    range.setEnd(last.node, end - last.start)
    const chip = ownerDocument.createElement('span')
    chip.className = 'word-component'
    chip.contentEditable = 'false'
    chip.dataset.marker = match[0]
    chip.dataset.key = key
    chip.title = 'Настроить поле'
    chip.textContent = labels.get(key) || key
    range.deleteContents()
    range.insertNode(chip)
  }
}

export function highlightField(body: HTMLElement, key: string) {
  for (const chip of body.querySelectorAll<HTMLElement>('.word-component')) {
    chip.classList.toggle('active', chip.dataset.key === key)
  }
}

function collectTextNodes(row: HTMLElement, visible: string) {
  const walker = row.ownerDocument.createTreeWalker(row, NodeFilter.SHOW_TEXT)
  const nodes: { node: Node; start: number; end: number }[] = []
  let offset = 0
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.parentElement?.closest('p') !== row) continue
    const text = node.textContent || ''
    const start = visible.indexOf(text, offset)
    if (start < 0) continue
    offset = start + text.length
    nodes.push({ node, start, end: offset })
  }
  return nodes
}
