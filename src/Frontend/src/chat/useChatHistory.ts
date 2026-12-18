import { useEffect, useRef, useState } from 'react'
import { api, errorMessage, type Turn } from '../shared/api'

const historyLimit = 40

function readMessages(id: string, signal: AbortSignal, before?: number) {
  const params = new URLSearchParams({ limit: String(historyLimit) })
  if (before) params.set('before', String(before))
  return api<Turn[]>(`chats/${id}/messages?${params}`, { signal })
}

function mergeHistory(current: Turn[], latest: Turn[]) {
  const first = latest[0]?.id
  if (!first) return latest
  return [...current.filter(turn => turn.id !== undefined && turn.id < first), ...latest]
}

export function useConversationScroll(turns: Turn[], pending: Turn | undefined) {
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

export function useChatHistory(onError: (message: string) => void) {
  const [id, setId] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const [loading, setLoading] = useState(false)
  const [hasEarlier, setHasEarlier] = useState(false)
  const [loadingEarlier, setLoadingEarlier] = useState(false)
  const selected = useRef('')
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])

  function select(chatId: string) {
    request.current?.abort()
    selected.current = chatId
    setId(chatId)
    setTurns([])
    setHasEarlier(false)
    setLoadingEarlier(false)
    setLoading(false)
  }

  async function load(chatId: string, preservePosition?: () => void, replace = false) {
    if (!chatId || selected.current !== chatId) return
    const before = preservePosition ? turns[0]?.id : undefined
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setLoadingEarlier(!!before)
    setLoading(!before)
    try {
      const rows = await readMessages(chatId, controller.signal, before)
      if (controller.signal.aborted) return
      if (replace || before || turns.length < historyLimit || chatId !== id) setHasEarlier(rows.length === historyLimit)
      if (before && rows.length) preservePosition?.()
      if (replace) setTurns(rows)
      else if (before) setTurns(current => [...rows, ...current])
      else setTurns(current => mergeHistory(current, rows))
    } catch (error) {
      if (!controller.signal.aborted) onError(errorMessage(error))
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false)
        setLoadingEarlier(false)
      }
    }
  }

  return { id, selected, select, load, turns, loading, hasEarlier, loadingEarlier }
}
