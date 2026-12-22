import { buildPostOptions, requestApiResponse } from '../shared/http/client'
import { type Chat } from './chatTypes'

import type { MessageInput } from './chatCommands'
export type ReplyProgressState = { answer: string; status: string }
type ChatStreamEvent = { type: 'token' | 'status' | 'error'; text: string } | { type: 'done'; chat: Chat }
const interrupted = 'Соединение прервано до завершения ответа.'

function parseChatStreamEvent(line: string): ChatStreamEvent | undefined {
  if (!line.startsWith('data:')) return
  let event: unknown
  try {
    event = JSON.parse(line.slice('data:'.length))
  } catch {
    throw new Error(interrupted)
  }
  if (!event || typeof event !== 'object' || !('type' in event)) throw new Error(interrupted)
  if (event.type === 'done') {
    if (!('chat' in event)) throw new Error(interrupted)
    const chat = event.chat
    if (
      chat &&
      typeof chat === 'object' &&
      'id' in chat &&
      typeof chat.id === 'string' &&
      'title' in chat &&
      typeof chat.title === 'string' &&
      'updatedAt' in chat &&
      typeof chat.updatedAt === 'string'
    ) {
      return { type: 'done', chat: { id: chat.id, title: chat.title, updatedAt: chat.updatedAt } }
    }
    throw new Error(interrupted)
  }
  if (event.type !== 'token' && event.type !== 'status' && event.type !== 'error') return
  if (!('text' in event) || typeof event.text !== 'string') throw new Error(interrupted)
  return { type: event.type, text: event.text }
}

export async function streamChatReply(
  chatId: string,
  input: MessageInput,
  signal: AbortSignal,
  onProgress: (progress: ReplyProgressState) => void
): Promise<Chat> {
  const response = await requestApiResponse(`chats/${chatId}/messages`, { ...buildPostOptions(input), signal })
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
        const event = parseChatStreamEvent(line)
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
