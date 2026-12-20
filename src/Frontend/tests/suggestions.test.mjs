import assert from 'node:assert/strict'
import test from 'node:test'
import { buildSuggestions } from '../src/chat/suggestions.ts'

test('uses both catalogs and preserves the exact template title for selection', () => {
  const suggestions = buildSuggestions({
    templates: ['Заявление', 'Справка'],
    documents: ['Порядок приёма', 'Правила'],
  })

  assert.deepEqual(suggestions.map(item => item.mode), ['document', 'question', 'document'])
  assert.equal(suggestions[0].text, 'Заявление')
  assert.ok(suggestions[1].text.includes('Порядок приёма'))
})

test('filters duplicates and empty titles when only knowledge is available', () => {
  const suggestions = buildSuggestions({ templates: [], documents: [' ', 'Правила', ' правила '] })

  assert.equal(suggestions.length, 1)
  assert.equal(suggestions[0].mode, 'question')
})

test('does not invent examples for empty catalogs', () => {
  assert.deepEqual(buildSuggestions({ templates: [], documents: [] }), [])
})
