import { type Dispatch, type SetStateAction, useEffect, useRef, useState } from 'react'
import { searchDelayMs } from '../shared/useResource'
import { fetchChats, chatPageSize } from './chatApi'
import { errorMessage } from '../shared/http/errors'
import { type Chat } from './chatTypes'

export type ChatList = ReturnType<typeof useChatList>

export function useChatList() {
  const [rows, setRows] = useState<Chat[]>([])
  const [query, setQuery] = useState('')
  const currentQuery = useRef('')
  const search = query.trim()

  const { request, loading, setLoading, hasNextPage, setHasNextPage, error, load } = useChatPages(search, setRows)

  useEffect(() => {
    currentQuery.current = search
    setRows([])
    setHasNextPage(false)
    setLoading(true)
    const timer = window.setTimeout(() => void load(0), search ? searchDelayMs : 0)
    return () => {
      window.clearTimeout(timer)
      request.current?.abort()
      request.current = null
    }
  }, [search])

  function promote(chat: Chat) {
    setRows((previous) => {
      const rest = previous.filter((item) => item.id !== chat.id)
      if (!chat.title.toLocaleLowerCase().includes(currentQuery.current.toLocaleLowerCase())) return rest
      return [chat, ...rest]
    })
  }

  function remove(id: string) {
    setRows((previous) => previous.filter((chat) => chat.id !== id))
  }

  return { rows, query, setQuery, loading, error, hasNextPage, promote, remove, next: () => load(rows.length) }
}

function useChatPages(search: string, setRows: Dispatch<SetStateAction<Chat[]>>) {
  const [hasNextPage, setHasNextPage] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const request = useRef<AbortController | null>(null)
  async function load(offset: number) {
    if (request.current) return
    const controller = new AbortController()
    request.current = controller

    setLoading(true)
    setError('')
    try {
      const page = await fetchChats(search, offset, controller.signal)
      if (controller.signal.aborted) return
      setRows((previous) => {
        const known = new Set(previous.map((chat) => chat.id))
        return [...previous, ...page.filter((chat) => !known.has(chat.id))]
      })
      setHasNextPage(page.length === chatPageSize)
    } catch (error) {
      if (!controller.signal.aborted) setError(errorMessage(error))
    } finally {
      if (request.current === controller) {
        request.current = null
        setLoading(false)
      }
    }
  }

  return { request, loading, setLoading, hasNextPage, setHasNextPage, error, load }
}
