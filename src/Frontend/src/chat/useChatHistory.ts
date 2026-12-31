import { useResources } from '../shared/ResourceProvider'
import { freshnessMs } from '../shared/resourceStore'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { fetchChatMessages, historyLimit } from './chatApi'
import { errorMessage } from '../shared/http/errors'
import { type Turn } from './chatTypes'

function mergeChatTurns(current: Turn[], latest: Turn[]) {
  const first = latest[0]?.id
  if (!first) return latest
  return [...current.filter((turn) => turn.id !== undefined && turn.id < first), ...latest]
}

export function scrollConversation(view: HTMLElement, offset = 0) {
  view.scrollTop = view.scrollHeight - offset
}

export function useConversationScroll(turns: Turn[], pending: string | undefined) {
  const conversation = useRef<HTMLElement>(null)
  const scrollOffsetRef = useRef<number | null>(null)
  useLayoutEffect(() => {
    const view = conversation.current
    if (!view) return
    const previousScrollOffset = scrollOffsetRef.current
    scrollConversation(view, previousScrollOffset ?? 0)
    scrollOffsetRef.current = null
  }, [turns, pending])
  function preserveScrollPosition() {
    const view = conversation.current
    scrollOffsetRef.current = view ? view.scrollHeight - view.scrollTop : null
  }
  return { conversation, preserveScrollPosition }
}

type ChatHistoryPage = { turns: Turn[]; hasEarlier: boolean }
type HistoryLoadAction = 'open' | 'earlier' | 'refresh'
const emptyHistory: ChatHistoryPage = { turns: [], hasEarlier: false }

function getHistoryCursor(page: ChatHistoryPage, action: HistoryLoadAction) {
  if (action === 'earlier') return page.turns[0]?.id
}

function applyHistoryPage(current: ChatHistoryPage, rows: Turn[], action: HistoryLoadAction): ChatHistoryPage {
  const fullPage = rows.length === historyLimit
  if (action === 'open') return { turns: rows, hasEarlier: fullPage }
  if (action === 'earlier') return { turns: [...rows, ...current.turns], hasEarlier: fullPage }
  const hasEarlier = current.turns.length >= historyLimit ? current.hasEarlier : fullPage
  return { turns: mergeChatTurns(current.turns, rows), hasEarlier }
}

function historyKey(chatId: string) {
  return 'history:' + chatId
}

export function useChatHistory(onError: (message: string) => void) {
  const { id, page, selectChat, loadHistoryPage, loading, resources, selectedChatIdRef } = useHistoryPages(onError)

  function openHistory(chatId: string) {
    selectChat(chatId)
    if (resources.age(historyKey(chatId)) >= freshnessMs) return loadHistoryPage(chatId, 'open')
  }
  return {
    id,
    selectedChatIdRef,
    forget: (chatId: string) => resources.remove(historyKey(chatId)),
    selectChat,
    openHistory,
    ...page,
    refreshHistory: (chatId: string) => loadHistoryPage(chatId, 'refresh'),
    loadEarlierMessages: async (preserve: () => void) => {
      if (page.turns[0]?.id) await loadHistoryPage(id, 'earlier', preserve)
    },
    loading: loading === 'open' || loading === 'refresh',
    loadingEarlier: loading === 'earlier',
  }
}

function useHistoryPages(onError: (message: string) => void) {
  const resources = useResources()
  const [id, setId] = useState('')
  const [page, setPage] = useState(emptyHistory)
  const [loading, setLoading] = useState<HistoryLoadAction>()
  const selectedChatIdRef = useRef('')
  const historyRequestRef = useRef<AbortController | null>(null)
  useEffect(() => () => historyRequestRef.current?.abort(), [])
  function selectChat(chatId: string) {
    historyRequestRef.current?.abort()
    selectedChatIdRef.current = chatId
    setId(chatId)
    const key = historyKey(chatId)
    const saved = resources.store.getState().entries.get(key)?.value as ChatHistoryPage | undefined
    setPage(saved ?? emptyHistory)
    setLoading(undefined)
  }
  async function loadHistoryPage(chatId: string, action: HistoryLoadAction, preserveScrollPosition?: () => void) {
    if (!chatId || selectedChatIdRef.current !== chatId) return
    const beforeTurnId = getHistoryCursor(page, action)
    historyRequestRef.current?.abort()
    const controller = new AbortController()
    historyRequestRef.current = controller
    setLoading(action)
    try {
      const rows = await fetchChatMessages(chatId, controller.signal, beforeTurnId)
      if (controller.signal.aborted) return
      if (rows.length) preserveScrollPosition?.()
      const next = applyHistoryPage(page, rows, action)
      resources.save(historyKey(chatId), { value: next, updatedAt: Date.now() })
      setPage(next)
    } catch (error) {
      if (!controller.signal.aborted) onError(errorMessage(error))
    } finally {
      if (!controller.signal.aborted) setLoading(undefined)
    }
  }
  return { id, page, selectChat, loadHistoryPage, loading, resources, selectedChatIdRef }
}
