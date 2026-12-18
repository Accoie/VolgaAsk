import { type Dispatch, type SetStateAction, useEffect, useRef, useState } from 'react'
import { searchDelayMs } from '../shared/useResource'
import { api, errorMessage, type Chat } from '../shared/api'

const pageSize = 30

export type ChatList = ReturnType<typeof useChatList>

export function useChatList() {
  const [rows, setRows] = useState<Chat[]>([])
  const [query, setQuery] = useState('')
  const currentQuery = useRef('')
  const search = query.trim()

  const { request, loading, setLoading, more, setMore, error, load } = useChatPages(search, setRows)

  useEffect(() => {
    currentQuery.current = search
    setRows([])
    setMore(false)
    setLoading(true)
    const timer = window.setTimeout(() => void load(0), search ? searchDelayMs : 0)
    return () => {
      window.clearTimeout(timer)
      request.current?.abort()
      request.current = null
    }
  }, [search])

  function promote(chat: Chat) {
    setRows(previous => {
      const rest = previous.filter(item => item.id !== chat.id)
      if (!chat.title.toLocaleLowerCase().includes(currentQuery.current.toLocaleLowerCase())) return rest
      return [chat, ...rest]
    })
  }

  function remove(id: string) {
    setRows(previous => previous.filter(chat => chat.id !== id))
  }

  return { rows, query, setQuery, loading, error, more, promote, remove, next: () => load(rows.length) }
}

function useChatPages(search: string, setRows: Dispatch<SetStateAction<Chat[]>>) {
  const [more, setMore] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const request = useRef<AbortController | null>(null)
  async function load(offset: number) {
    if (request.current) return
    const controller = new AbortController()
    request.current = controller
    const params = new URLSearchParams({ offset: String(offset), limit: String(pageSize), search })
    setLoading(true)
    setError('')
    try {
      const page = await api<Chat[]>('chats?' + params, { signal: controller.signal })
      if (controller.signal.aborted) return
      setRows(previous => {
        const known = new Set(previous.map(chat => chat.id))
        return [...previous, ...page.filter(chat => !known.has(chat.id))]
      })
      setMore(page.length === pageSize)
    } catch (error) {
      if (!controller.signal.aborted) setError(errorMessage(error))
    } finally {
      if (request.current === controller) {
        request.current = null
        setLoading(false)
      }
    }
  }

  return { request, loading, setLoading, more, setMore, error, load }
}
