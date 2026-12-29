import { buildPostOptions, requestApiResponse } from '../shared/http/client'
import { type Chat } from './chatTypes'

import type { MessageInput } from './chatCommands'
export type ReplyProgressState = { answer: string; status: string }
type ChatStreamEvent = { type: 'token' | 'status' | 'error'; text: string } | { type: 'done'; chat: Chat }
const interrupted = 'Соединение прервано до завершения ответа.'

function readChat(value: unknown): Chat {
  if (!value || typeof value !== 'object') throw new Error(interrupted)
  if (!('id' in value) || typeof value.id !== 'string') throw new Error(interrupted)
  if (!('title' in value) || typeof value.title !== 'string') throw new Error(interrupted)
  if (!('updatedAt' in value) || typeof value.updatedAt !== 'string') throw new Error(interrupted)
  return { id: value.id, title: value.title, updatedAt: value.updatedAt }
}

function decodeEvent(line: string): unknown {
  try {
    return JSON.parse(line.slice('data:'.length))
  } catch {
    throw new Error(interrupted)
  }
}

function readEventText(event: object) {
  if (!('text' in event) || typeof event.text !== 'string') throw new Error(interrupted)
  return event.text
}

function parseChatStreamEvent(line: string): ChatStreamEvent | undefined {
  if (!line.startsWith('data:')) return
  const event = decodeEvent(line)
  if (!event || typeof event !== 'object' || !('type' in event)) throw new Error(interrupted)
  switch (event.type) {
    case 'done':
      if (!('chat' in event)) throw new Error(interrupted)
      return { type: 'done', chat: readChat(event.chat) }
    case 'error':
    case 'status':
    case 'token':
      return { type: event.type, text: readEventText(event) }
  }
}

function applyEvents(lines: string[], progress: ReplyProgressState) {
  for (const line of lines) {
    const event = parseChatStreamEvent(line)
    if (!event) continue
    switch (event.type) {
      case 'done':
        return event.chat
      case 'error':
        throw new Error(event.text)
      case 'token':
        progress.answer += event.text
        break
      case 'status':
        progress.status = event.text
    }
  }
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
  const progress = { answer: '', status: '' }
  try {
    while (true) {
      const chunk = await reader.read()
      if (chunk.done) throw new Error(interrupted)
      const lines = (pending + chunk.value).split('\n')
      pending = lines.pop() ?? ''
      if (!lines.length) continue
      const chat = applyEvents(lines, progress)
      if (chat) return chat
      onProgress({ ...progress })
    }
  } finally {
    reader.releaseLock()
  }
}
