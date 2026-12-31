import { useInfiniteQuery, useQueryClient, type InfiniteData } from '@tanstack/react-query'
import { useState } from 'react'
import { searchDelayMs } from '../shared/useResource'
import { waitForInput } from '../shared/usePolling'
import { fetchChats, chatPageSize } from './chatApi'
import { errorMessage } from '../shared/http/errors'
import type { Chat } from './chatTypes'

export type ChatList = ReturnType<typeof useChatList>
type ChatPage = { rows: Chat[]; hasMore: boolean }
const chatListKey = ['chats'] as const

function collectChats(pages: ChatPage[]) {
  const chats = new Map<string, Chat>()
  for (const page of pages) {
    for (const chat of page.rows) {
      if (!chats.has(chat.id)) chats.set(chat.id, chat)
    }
  }
  return Array.from(chats.values())
}

function selectChatRows(data: InfiniteData<ChatPage>) {
  return collectChats(data.pages)
}

function useChatListUpdates() {
  const client = useQueryClient()

  function updateLists(id: string, updated?: Chat) {
    const lists = client.getQueriesData<InfiniteData<ChatPage>>({ queryKey: chatListKey })
    for (const [key, data] of lists) {
      const search = key[1]
      if (!data || typeof search !== 'string') continue
      const pages = data.pages.map((page) => ({
        ...page,
        rows: page.rows.filter((chat) => chat.id !== id),
      }))
      if (updated && updated.title.toLocaleLowerCase().includes(search.toLocaleLowerCase())) {
        pages[0]?.rows.unshift(updated)
      }
      client.setQueryData(key, { ...data, pages }, { updatedAt: client.getQueryState(key)?.dataUpdatedAt })
    }
  }

  return {
    moveChatToTop: (chat: Chat) => updateLists(chat.id, chat),
    removeFromList: (id: string) => updateLists(id),
  }
}

export function useChatList() {
  const [query, setQuery] = useState('')
  const search = query.trim()
  const updates = useChatListUpdates()
  const list = useInfiniteQuery({
    queryKey: [...chatListKey, search],
    initialPageParam: 0,
    select: selectChatRows,
    queryFn: async ({ pageParam, signal }) => {
      if (search && pageParam === 0) await waitForInput(searchDelayMs, signal)
      const rows = await fetchChats(search, pageParam, signal)
      return { rows, hasMore: rows.length === chatPageSize }
    },
    getNextPageParam: (last, pages) => {
      if (last.hasMore) return collectChats(pages).length
    },
  })

  return {
    ...updates,
    rows: list.data ?? [],
    query,
    setQuery,
    loading: list.isLoading || list.isFetchingNextPage,
    error: list.error ? errorMessage(list.error) : '',
    hasNextPage: list.hasNextPage,
    next: () => list.fetchNextPage({ cancelRefetch: false }),
  }
}
