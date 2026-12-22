import { useEffect, useRef, useState } from 'react'
import { fetchMessages, historyLimit } from './chatApi'
import { errorMessage } from '../shared/http/errors'
import { type Turn } from './chatTypes'

function mergeHistory(current: Turn[], latest: Turn[]) {
  const first = latest[0]?.id
  if (!first) return latest
  return [...current.filter((turn) => turn.id !== undefined && turn.id < first), ...latest]
}

export function useConversationScroll(turns: Turn[], pending: string | undefined) {
  const conversation = useRef<HTMLElement>(null)
  const previousHeight = useRef<number | null>(null)
  useEffect(() => {
    const view = conversation.current
    if (!view) return
    const before = previousHeight.current
    view.scrollTop = before === null ? view.scrollHeight : view.scrollHeight - before
    previousHeight.current = null
  }, [turns, pending])
  function preservePosition() {
    const view = conversation.current
    previousHeight.current = view ? view.scrollHeight - view.scrollTop : null
  }
  return { conversation, preservePosition }
}

type HistoryPage = { turns: Turn[]; hasEarlier: boolean }
type LoadAction = 'open' | 'earlier' | 'refresh'
const emptyHistory: HistoryPage = { turns: [], hasEarlier: false }

function applyPage(current: HistoryPage, rows: Turn[], action: LoadAction): HistoryPage {
  const fullPage = rows.length === historyLimit
  if (action === 'open') return { turns: rows, hasEarlier: fullPage }
  if (action === 'earlier') return { turns: [...rows, ...current.turns], hasEarlier: fullPage }
  const hasEarlier = current.turns.length >= historyLimit ? current.hasEarlier : fullPage
  return { turns: mergeHistory(current.turns, rows), hasEarlier }
}

export function useChatHistory(onError: (message: string) => void) {
  const [id, setId] = useState('')
  const [page, setPage] = useState(emptyHistory)
  const [loading, setLoading] = useState<LoadAction>()
  const selected = useRef('')
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])
  function select(chatId: string) {
    request.current?.abort()
    selected.current = chatId
    setId(chatId)
    setPage(emptyHistory)
    setLoading(undefined)
  }
  async function load(chatId: string, action: LoadAction, preservePosition?: () => void) {
    if (!chatId || selected.current !== chatId) return
    const before = action === 'earlier' ? page.turns[0]?.id : undefined
    if (action === 'earlier' && !before) return
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setLoading(action)
    try {
      const rows = await fetchMessages(chatId, controller.signal, before)
      if (controller.signal.aborted) return
      if (rows.length) preservePosition?.()
      setPage((current) => applyPage(current, rows, action))
    } catch (error) {
      if (!controller.signal.aborted) onError(errorMessage(error))
    } finally {
      if (!controller.signal.aborted) setLoading(undefined)
    }
  }
  function openHistory(chatId: string) {
    select(chatId)
    return load(chatId, 'open')
  }
  return {
    id,
    selected,
    select,
    openHistory,
    ...page,
    refreshHistory: (chatId: string) => load(chatId, 'refresh'),
    loadEarlierMessages: (preserve: () => void) => load(id, 'earlier', preserve),
    loading: loading === 'open' || loading === 'refresh',
    loadingEarlier: loading === 'earlier',
  }
}
