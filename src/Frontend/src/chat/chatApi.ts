import { api, post } from '../shared/http/client'
import type { Chat, Turn, ReviewState } from './chatTypes'

export const historyLimit = 40
export const chatPageSize = 30
export function fetchMessages(id: string, signal: AbortSignal, before?: number) {
  const params = new URLSearchParams({ limit: String(historyLimit) })
  if (before) params.set('before', String(before))
  return api<Turn[]>(`chats/${id}/messages?${params}`, { signal })
}
export function fetchChats(search: string, offset: number, signal: AbortSignal) {
  const params = new URLSearchParams({ offset: String(offset), limit: String(chatPageSize), search })
  return api<Chat[]>('chats?' + params, { signal })
}
export function createChat(signal: AbortSignal) {
  return api<Chat>('chats', { ...post(), signal })
}
export function deleteChat(id: string) {
  return api(`chats/${id}`, { method: 'DELETE' })
}

export type ReviewStatus = { state: ReviewState; report?: string | null }
export function fetchReview(path: string, signal: AbortSignal) {
  return api<ReviewStatus>(path, { signal })
}
export function requestReview(path: string) {
  return api<ReviewStatus>(path, post())
}
