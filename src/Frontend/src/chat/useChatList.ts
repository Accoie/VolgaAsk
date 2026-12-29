import { useCallback, type Dispatch, type SetStateAction, useEffect, useRef, useState } from 'react'
import { searchDelayMs } from '../shared/useResource'
import { fetchChats, chatPageSize } from './chatApi'
import { errorMessage } from '../shared/http/errors'
import { type Chat } from './chatTypes'

export type ChatList = ReturnType<typeof useChatList>

export function useChatList() {
  const [rows, setRows] = useState<Chat[]>([])
  const [query, setSearchText] = useState('')
  const currentQueryRef = useRef('')
  const search = query.trim()

  const { chatListRequestRef, loading, setLoading, hasNextPage, setHasNextPage, error, loadChatPage } = useChatPages(
    search,
    setRows
  )

  useEffect(() => {
    currentQueryRef.current = search
    const timer = window.setTimeout(() => void loadChatPage(0), search ? searchDelayMs : 0)
    return () => {
      window.clearTimeout(timer)
      chatListRequestRef.current?.abort()
      chatListRequestRef.current = null
    }
  }, [search, chatListRequestRef, loadChatPage])

  function moveChatToTop(chat: Chat) {
    setRows((previous) => {
      const rest = previous.filter((item) => item.id !== chat.id)
      if (!chat.title.toLocaleLowerCase().includes(currentQueryRef.current.toLocaleLowerCase())) return rest
      return [chat, ...rest]
    })
  }

  function removeFromList(id: string) {
    setRows((previous) => previous.filter((chat) => chat.id !== id))
  }

  return {
    rows,
    query,
    setQuery(value: string) {
      if (value.trim() !== search) {
        chatListRequestRef.current?.abort()
        setRows([])
        setHasNextPage(false)
        setLoading(true)
      }
      setSearchText(value)
    },
    loading,
    error,
    hasNextPage,
    moveChatToTop,
    removeFromList,
    next: () => loadChatPage(rows.length),
  }
}

function useChatPages(search: string, setRows: Dispatch<SetStateAction<Chat[]>>) {
  const [hasNextPage, setHasNextPage] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const chatListRequestRef = useRef<AbortController | null>(null)
  const loadChatPage = useCallback(async (offset: number) => {
    if (chatListRequestRef.current) return
    const controller = new AbortController()
    chatListRequestRef.current = controller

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
      if (chatListRequestRef.current === controller) {
        chatListRequestRef.current = null
        setLoading(false)
      }
    }
  }, [search, setRows])

  return { chatListRequestRef, loading, setLoading, hasNextPage, setHasNextPage, error, loadChatPage }
}
