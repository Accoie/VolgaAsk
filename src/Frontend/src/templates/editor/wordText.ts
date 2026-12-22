export const countCharacters = (text: string) => Array.from(text).length

export function readWordText(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return node.textContent || ''
  if (node.nodeType === Node.ELEMENT_NODE) {
    const element = node as HTMLElement
    if (element.dataset.marker) return element.dataset.marker
    if (element.classList.contains('docx-tab-stop')) return '\t'
    if (element.tagName === 'BR') return '\n'
    if (element.tagName === 'P') return ''
  }
  return Array.from(node.childNodes, readWordText).join('')
}

export function readParagraphText(row: HTMLElement) {
  const nodes = Array.from(row.childNodes)
  if (row.isContentEditable && row.lastChild?.nodeName === 'BR') nodes.pop()
  return nodes.map(readWordText).join('')
}

export function findTextChange(original: string, updated: string) {
  const before = Array.from(original)
  const after = Array.from(updated)
  let start = 0
  while (start < before.length && start < after.length && before[start] === after[start]) start++
  let end = before.length
  let tail = after.length
  while (end > start && tail > start && before[end - 1] === after[tail - 1]) {
    end--
    tail--
  }
  return { start, end, text: after.slice(start, tail).join('') }
}
