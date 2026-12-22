import { useEffect, useRef, useState } from 'react'
import { createChat, deleteChat } from './chatApi'
import { createObservable } from '../shared/observable'
import { errorMessage } from '../shared/http/errors'
import { type Chat } from './chatTypes'
import { streamReply, type Progress } from './chatStream'
import { messageInput, type SendMessage } from './chatCommands'
import { useComposer } from './ChatComposer'
import type { Example } from './ChatWelcome'
import { useChatList } from './useChatList'
import { useChatHistory } from './useChatHistory'

export type Reply = { question: string; progress: ReturnType<typeof createObservable<Progress>> }

function useReplies() {
  const [streams, setStreams] = useState<Record<string, Reply>>({})
  const active = useRef(new Map<string, AbortController>())
  useEffect(() => {
    const requests = active.current
    return () => {
      for (const controller of requests.values()) controller.abort()
    }
  }, [])

  function finish(id: string) {
    active.current.delete(id)
    setStreams((current) => {
      const next = { ...current }
      delete next[id]
      return next
    })
  }

  function start(id: string, question: string) {
    const progress = createObservable<Progress>({ answer: '', status: '' })
    setStreams((current) => ({ ...current, [id]: { question, progress } }))
    return progress.set
  }
  return { active: active.current, streams, start, finish }
}

export function useChatSession(example: Example | undefined, showChat: () => void) {
  const [error, setError] = useState('')
  const [changing, setChanging] = useState(false)
  const chatList = useChatList()
  const history = useChatHistory(setError)
  const composer = useComposer(example)
  const replies = useReplies()
  const { id, selected } = history
  const pending = replies.streams[id]
  const loading = history.loading || changing
  const busy = loading || !!pending

  function open(chatId: string) {
    setError('')
    showChat()
    composer.reset()
    void history.openHistory(chatId)
  }

  async function removeChat(chat: Chat) {
    if (busy || replies.active.has(chat.id)) return
    setChanging(true)
    setError('')
    try {
      await deleteChat(chat.id)
      chatList.remove(chat.id)
      if (selected.current === chat.id) open('')
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      showChat()
      setChanging(false)
    }
  }

  const send = createMessageSender({ history, composer, replies, chatList, setChanging, setError, busy })
  return {
    history,
    composer,
    chatList,
    loading,
    busy,
    pending,
    error,
    send,
    open,
    removeChat,
    streaming: (chatId: string) => !!replies.streams[chatId],
  }
}

type SendContext = {
  history: ReturnType<typeof useChatHistory>
  composer: ReturnType<typeof useComposer>
  replies: ReturnType<typeof useReplies>
  chatList: ReturnType<typeof useChatList>
  setChanging: (busy: boolean) => void
  setError: (message: string) => void
  busy: boolean
}

async function startChat({ history, replies, chatList, setChanging }: SendContext, controller: AbortController) {
  setChanging(true)
  replies.active.set('', controller)
  try {
    const chat = await createChat(controller.signal)
    chatList.promote(chat)
    history.select(chat.id)
    return chat.id
  } finally {
    replies.active.delete('')
    setChanging(false)
  }
}

function createMessageSender(context: SendContext): SendMessage {
  const { busy, history, composer, replies, chatList, setError } = context
  return async (command) => {
    const input = messageInput(command)
    const { question } = input
    let chatId = history.id
    if (!question || busy || replies.active.has(chatId)) return
    const controller = new AbortController()
    setError('')
    if (command.kind === 'message') composer.draft.set('')
    try {
      if (!chatId) chatId = await startChat(context, controller)
      if (controller.signal.aborted) return
      replies.active.set(chatId, controller)
      const onProgress = replies.start(chatId, question)
      const expectedTurnId = history.turns.at(-1)?.id
      const updated = await streamReply(chatId, { ...input, expectedTurnId }, controller.signal, onProgress)
      chatList.promote(updated)
      if (history.selected.current !== chatId) return
      await history.refreshHistory(chatId)
      if (history.selected.current === chatId) {
        composer.setRevision(null)
        composer.setMode('auto')
      }
    } catch (error) {
      if (controller.signal.aborted || history.selected.current !== chatId) return
      if (command.kind === 'message' && !composer.draft.get()) composer.draft.set(command.text)
      if (composer.revision) {
        composer.setRevision(null)
        composer.setMode('auto')
      }
      if (chatId) await history.refreshHistory(chatId)
      if (history.selected.current === chatId) setError(errorMessage(error))
    } finally {
      replies.finish(chatId)
    }
  }
}

export type ChatSession = ReturnType<typeof useChatSession>
