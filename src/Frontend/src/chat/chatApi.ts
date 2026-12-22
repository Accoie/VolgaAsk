import { requestJson, buildPostOptions } from '../shared/http/client'
import type { Chat, Turn, ReviewState } from './chatTypes'

export const historyLimit = 40
export const chatPageSize = 30
export function fetchChatMessages(id: string, signal: AbortSignal, before?: number) {
  const params = new URLSearchParams({ limit: String(historyLimit) })
  if (before) params.set('before', String(before))
  return requestJson<Turn[]>(`chats/${id}/messages?${params}`, { signal })
}
export function fetchChats(search: string, offset: number, signal: AbortSignal) {
  const params = new URLSearchParams({ offset: String(offset), limit: String(chatPageSize), search })
  return requestJson<Chat[]>('chats?' + params, { signal })
}
export function createChat(signal: AbortSignal) {
  return requestJson<Chat>('chats', { ...buildPostOptions(), signal })
}
export function deleteChat(id: string) {
  return requestJson(`chats/${id}`, { method: 'DELETE' })
}

export type DocumentReviewStatus = { state: ReviewState; report?: string | null }
export function fetchDocumentReview(path: string, signal: AbortSignal) {
  return requestJson<DocumentReviewStatus>(path, { signal })
}
export function requestDocumentReview(path: string) {
  return requestJson<DocumentReviewStatus>(path, buildPostOptions())
}
