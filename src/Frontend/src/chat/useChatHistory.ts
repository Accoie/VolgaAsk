import { isCancelledError, queryOptions, useQueryClient } from '@tanstack/react-query'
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

export function historyKey(chatId: string) {
  return ['history', chatId] as const
}

function historyQuery(chatId: string, page: ChatHistoryPage, action: HistoryLoadAction) {
  const cursor = getHistoryCursor(page, action)
  return queryOptions({
    queryKey: historyKey(chatId),
    ...(action !== 'open' && { staleTime: 0 }),
    queryFn: async ({ signal }) => {
      const rows = await fetchChatMessages(chatId, signal, cursor)
      return applyHistoryPage(page, rows, action)
    },
  })
}

export function useChatHistory(onError: (message: string) => void) {
  const client = useQueryClient()
  const [id, setId] = useState('')
  const [page, setPage] = useState(emptyHistory)
  const [loading, setLoading] = useState<HistoryLoadAction>()
  const selectedChatIdRef = useRef('')

  useEffect(() => () => {
    void client.cancelQueries({ queryKey: historyKey(selectedChatIdRef.current) })
  }, [client])

  function selectChat(chatId: string) {
    void client.cancelQueries({ queryKey: historyKey(selectedChatIdRef.current) })
    selectedChatIdRef.current = chatId
    setId(chatId)
    setPage(client.getQueryData<ChatHistoryPage>(historyKey(chatId)) ?? emptyHistory)
    setLoading(undefined)
  }

  async function loadHistoryPage(chatId: string, action: HistoryLoadAction, preserve?: () => void) {
    if (!chatId || selectedChatIdRef.current !== chatId) return
    setLoading(action)
    try {
      const next = await client.fetchQuery(historyQuery(chatId, page, action))
      if (selectedChatIdRef.current !== chatId) return
      if (next.turns.length > page.turns.length) preserve?.()
      setPage(next)
    } catch (error) {
      if (!isCancelledError(error)) onError(errorMessage(error))
    } finally {
      if (selectedChatIdRef.current === chatId) setLoading(undefined)
    }
  }

  return {
    id,
    selectedChatIdRef,
    forget: (chatId: string) => client.removeQueries({ queryKey: historyKey(chatId) }),
    selectChat,
    openHistory(chatId: string) {
      selectChat(chatId)
      return loadHistoryPage(chatId, 'open')
    },
    ...page,
    refreshHistory: (chatId: string) => loadHistoryPage(chatId, 'refresh'),
    loadEarlierMessages: async (preserve: () => void) => {
      if (page.turns[0]?.id) await loadHistoryPage(id, 'earlier', preserve)
    },
    loading: loading === 'open' || loading === 'refresh',
    loadingEarlier: loading === 'earlier',
  }
}
