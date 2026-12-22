export type Example = { mode: 'document' | 'question'; text: string }
export type SuggestionTopics = { templates: string[]; documents: string[] }

const intentLabels = {
  document: 'Оформить документ',
  question: 'Получить справочный ответ',
}
export const intentActions = (Object.keys(intentLabels) as Example['mode'][]).map((mode) => ({
  mode,
  label: intentLabels[mode],
}))
export function intentLabel(mode: Example['mode']) {
  return intentLabels[mode]
}

export function buildSuggestions({ templates, documents }: SuggestionTopics): Example[] {
  const examples: Example[] = []
  const seen = new Set<string>()

  function include(mode: Example['mode'], title?: string) {
    const name = title?.trim()
    if (!name || seen.has(name.toLowerCase())) return
    seen.add(name.toLowerCase())
    const text = mode === 'document' ? name : 'О чём говорится в документе «' + name + '»?'
    examples.push({ mode, text })
  }

  for (let index = 0; index < Math.max(templates.length, documents.length); index++) {
    include('document', templates[index])
    include('question', documents[index])
  }
  return examples.slice(0, 3)
}
