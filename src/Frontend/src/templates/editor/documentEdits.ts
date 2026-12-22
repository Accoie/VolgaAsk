import { fieldMarker } from '../fieldMarker'
import type { WordEdit } from './wordTypes'

type ParagraphText = { text: string }
const formatFieldMarker = (key: string) => '{{ ' + key + ' }}'
export function collectFieldKeys(blocks: ParagraphText[]) {
  const keys = new Set<string>()
  for (const block of blocks) {
    for (const match of block.text.matchAll(fieldMarker)) {
      if (match[1]) keys.add(match[1])
    }
  }
  return keys
}

export function applyParagraphEdits(initial: ParagraphText[], edits: WordEdit[]) {
  const blocks = initial.map((block) => ({ ...block }))
  for (const edit of edits) {
    const block = blocks[edit.paragraph]
    if (!block) throw new Error('Абзац черновика не найден.')
    const chars = Array.from(block.text)
    const value = edit.component ? formatFieldMarker(edit.component) : edit.text
    block.text = edit.deleteParagraph ? '' : chars.slice(0, edit.start).join('') + value + chars.slice(edit.end).join('')
  }
  return blocks
}
