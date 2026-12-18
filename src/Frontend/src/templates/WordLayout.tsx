import { fieldMarker } from './fieldMarker'
import { useEffect, useLayoutEffect, useRef } from 'react'
import { DocxViewer } from '../documents/DocxViewer'

export type WordSelection = { paragraph: number; start: number; end: number }
export type WordEdit = WordSelection & { text: string; component?: string; deleteParagraph?: boolean }

const characterCount = (text: string) => Array.from(text).length


function wordText(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return node.textContent || ''
  if (node.nodeType === Node.ELEMENT_NODE) {
    const element = node as HTMLElement
    if (element.dataset.marker) return element.dataset.marker
    if (element.classList.contains('docx-tab-stop')) return '\t'
    if (element.tagName === 'BR') return '\n'
    if (element.tagName === 'P') return ''
  }
  return Array.from(node.childNodes, wordText).join('')
}

function readRange(row: HTMLElement, range: Range): WordSelection {
  const size = characterCount(rowText(row))
  const measure = (container: Node, offset: number, end: boolean) => {
    const element = container.nodeType === Node.ELEMENT_NODE ? container as HTMLElement : container.parentElement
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

function rowText(row: HTMLElement) {
  const nodes = Array.from(row.childNodes)
  if (row.isContentEditable && row.lastChild?.nodeName === 'BR') nodes.pop()
  return nodes.map(wordText).join('')
}

function decorate(row: HTMLElement, labels: Map<string, string>) {
  const doc = row.ownerDocument
  const walker = doc.createTreeWalker(row, NodeFilter.SHOW_TEXT)
  const visible = rowText(row)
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
  for (const match of Array.from(visible.matchAll(fieldMarker)).reverse()) {
    const start = match.index!
    const end = start + match[0].length
    const first = nodes.find(part => part.start <= start && part.end > start)
    const last = nodes.find(part => part.start < end && part.end >= end)
    if (!first || !last) continue
    const range = doc.createRange()
    range.setStart(first.node, start - first.start)
    range.setEnd(last.node, end - last.start)
    const chip = doc.createElement('span')
    chip.className = 'word-component'
    chip.contentEditable = 'false'
    chip.dataset.marker = match[0]
    chip.dataset.key = match[1]
    chip.title = 'Настроить поле'
    chip.textContent = labels.get(match[1]) || match[1]
    range.deleteContents()
    range.insertNode(chip)
  }
}

function difference(original: string, updated: string) {
  const before = Array.from(original)
  const after = Array.from(updated)
  let start = 0
  while (start < before.length && start < after.length && before[start] === after[start]) start++
  let end = before.length
  let tail = after.length
  while (end > start && tail > start && before[end - 1] === after[tail - 1]) { end--; tail-- }
  return { start, end, text: after.slice(start, tail).join('') }
}

function enableEditing(row: HTMLElement, text: string, change: (edit: WordEdit) => void) {
  row.contentEditable = 'true'
  row.spellcheck = false
  let previous = text
  row.onbeforeinput = event => {
    if (event.inputType === 'insertParagraph') {
      event.preventDefault()
      row.ownerDocument.execCommand('insertLineBreak')
    }
  }
  row.onpaste = event => {
    event.preventDefault()
    const plain = event.clipboardData?.getData('text/plain')
    if (plain) row.ownerDocument.execCommand('insertText', false, plain)
  }
  row.oninput = () => {
    const updated = rowText(row)
    if (previous === updated) return
    change({ paragraph: Number(row.dataset.paragraph), ...difference(previous, updated) })
    previous = updated
  }
}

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
    for (const bookmark of body.querySelectorAll<HTMLElement>('[id^="va_edit_para_"]')) {
      const row = bookmark.closest('p')
      if (!row) continue
      row.dataset.paragraph = bookmark.id.slice('va_edit_para_'.length)
      decorate(row, current.current.labels)
      const text = current.current.blocks[Number(row.dataset.paragraph)]
      if (rowText(row) === text) enableEditing(row, text, edit => current.current.change(edit))
    }
    body.onpointerup = event => {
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
      const key = chip.dataset.marker?.trim().slice(2, -2).trim()
      if (key) {
        const label = labels.get(key) || key
        if (chip.textContent !== label) chip.textContent = label
      }
    }
    if (rendered.current) highlightField(rendered.current, activeField)
  }, [labels, activeField])

  return <DocxViewer file={file} title="Макет шаблона DOCX" className="word-layout" onRender={prepareEditing} />
}

function highlightField(body: HTMLElement, key: string) {
  for (const chip of body.querySelectorAll<HTMLElement>('.word-component')) {
    chip.classList.toggle('active', chip.dataset.key === key)
  }
}

function readSelection(body: HTMLElement) {
  const selection = body.ownerDocument.getSelection()
  if (!selection?.rangeCount) return
  const range = selection.getRangeAt(0)
  const parent = (node: Node) => node.nodeType === Node.ELEMENT_NODE ? node as HTMLElement : node.parentElement
  const row = parent(range.startContainer)?.closest<HTMLElement>('p[data-paragraph]')
  if (!row?.isContentEditable || row !== parent(range.endContainer)?.closest('p[data-paragraph]')) return
  return readRange(row, range)
}

function emptyParagraph(target: EventTarget | null, blocks: string[]) {
  const row = (target as HTMLElement | null)?.closest?.<HTMLElement>('p[data-paragraph]')
  if (!row) return
  const paragraph = Number(row.dataset.paragraph)
  if (blocks[paragraph] === '') return { paragraph, start: 0, end: 0 }
}
