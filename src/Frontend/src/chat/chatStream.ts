import { post, request, type Chat, type IntentChoice } from '../shared/api'

export type ComposerMode = 'auto' | 'question' | 'document'
export type MessageMode = ComposerMode | 'confirm' | 'select'
export type SendMessage = (question: string, choice?: IntentChoice, mode?: MessageMode, selectedTemplateId?: string) => Promise<void>
type MessageInput = { question: string; mode: MessageMode; reviseFile?: string; choice?: IntentChoice; selectedTemplateId?: string }
type Progress = { answer: string; status: string }
type StreamEvent = { type: 'token' | 'status' | 'error'; text: string } | { type: 'done'; chat: Chat }
const interrupted = 'Соединение прервано до завершения ответа.'

function parseEvent(line: string): StreamEvent | undefined {
  if (!line.startsWith('data:')) return
  const event: unknown = JSON.parse(line.slice(5))
  if (!event || typeof event !== 'object' || !('type' in event)) throw new Error(interrupted)
  if (event.type === 'done' && 'chat' in event) {
    const chat = event.chat
    if (chat && typeof chat === 'object' && 'id' in chat && typeof chat.id === 'string'
      && 'title' in chat && typeof chat.title === 'string' && 'updatedAt' in chat && typeof chat.updatedAt === 'string') {
      return { type: 'done', chat: { id: chat.id, title: chat.title, updatedAt: chat.updatedAt } }
    }
  }
  if (event.type !== 'token' && event.type !== 'status' && event.type !== 'error') return
  if (!('text' in event) || typeof event.text !== 'string') throw new Error(interrupted)
  return { type: event.type, text: event.text }
}

export async function streamReply(chatId: string, input: MessageInput, signal: AbortSignal,
  onProgress: (progress: Progress) => void): Promise<Chat> {
  const response = await request(`chats/${chatId}/messages`, { ...post(input), signal })
  if (!response.body) throw new Error(interrupted)
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let pending = ''
  let answer = ''
  let status = ''
  try {
    while (true) {
      const chunk = await reader.read()
      if (chunk.done) throw new Error(interrupted)
      const lines = (pending + chunk.value).split('\n')
      pending = lines.pop() ?? ''
      for (const line of lines) {
        const event = parseEvent(line)
        if (!event) continue
        if (event.type === 'done') return event.chat
        if (event.type === 'error') throw new Error(event.text)
        if (event.type === 'token') answer += event.text
        if (event.type === 'status') status = event.text
      }
      if (lines.length) onProgress({ answer, status })
    }
  } finally {
    reader.releaseLock()
  }
}
