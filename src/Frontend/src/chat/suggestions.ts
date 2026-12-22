export type ChatSuggestion = { mode: 'document' | 'question'; text: string }
export type SuggestionTopics = { templates: string[]; documents: string[] }

const intentLabels = {
  document: 'Оформить документ',
  question: 'Получить справочный ответ',
}
export const intentActions = (Object.keys(intentLabels) as ChatSuggestion['mode'][]).map((mode) => ({
  mode,
  label: intentLabels[mode],
}))
export function getIntentLabel(mode: ChatSuggestion['mode']) {
  return intentLabels[mode]
}

export function buildSuggestions({ templates, documents }: SuggestionTopics): ChatSuggestion[] {
  const examples: ChatSuggestion[] = []
  const seen = new Set<string>()

  function addSuggestion(mode: ChatSuggestion['mode'], title?: string) {
    const name = title?.trim()
    if (!name || seen.has(name.toLowerCase())) return
    seen.add(name.toLowerCase())
    const text = mode === 'document' ? name : 'О чём говорится в документе «' + name + '»?'
    examples.push({ mode, text })
  }

  for (let index = 0; index < Math.max(templates.length, documents.length); index++) {
    addSuggestion('document', templates[index])
    addSuggestion('question', documents[index])
  }
  return examples.slice(0, 3)
}
