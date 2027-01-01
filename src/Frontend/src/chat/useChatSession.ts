import { useEffect, useRef, useState } from 'react'
import { createChat, deleteChat } from './chatApi'
import { createObservable } from '../shared/observable'
import { errorMessage } from '../shared/http/errors'
import { type Chat } from './chatTypes'
import { streamChatReply, type ReplyProgressState } from './chatStream'
import { buildMessageInput, type ChatCommand, type MessageInput, type SendMessage } from './chatCommands'
import { useChatComposer } from './ChatComposer'
import type { ChatSuggestion } from './ChatWelcome'
import { useChatList } from './useChatList'
import { useChatHistory } from './useChatHistory'

export type PendingChatReply = {
  question: string
  mode: MessageInput['mode']
  progress: ReturnType<typeof createObservable<ReplyProgressState>>
}

function useReplyStreams() {
  const [streams, setStreams] = useState<Record<string, PendingChatReply>>({})
  const active = useRef(new Map<string, AbortController>())
  useEffect(() => {
    const requests = active.current
    return () => {
      for (const controller of requests.values()) controller.abort()
    }
  }, [])

  function finishReply(id: string) {
    active.current.delete(id)
    setStreams((current) => {
      const next = { ...current }
      delete next[id]
      return next
    })
  }

  function trackReply(id: string, reply: PendingChatReply, controller: AbortController) {
    active.current.set(id, controller)
    setStreams((current) => ({ ...current, [id]: reply }))
  }
  return { active, streams, trackReply, finishReply }
}

export function useChatSession(example: ChatSuggestion | undefined, showChat: () => void) {
  const [error, setError] = useState('')
  const [changing, setChanging] = useState(false)
  const chatList = useChatList()
  const history = useChatHistory(setError)
  const composer = useChatComposer(example)
  const replies = useReplyStreams()
  const { id, selectedChatIdRef } = history
  const pending = replies.streams[id]
  const loading = history.loading || changing
  const busy = loading || !!pending

  function openChat(chatId: string) {
    setError('')
    showChat()
    composer.resetComposer()
    void history.openHistory(chatId)
  }

  async function removeChat(chat: Chat) {
    if (busy || replies.active.current.has(chat.id)) return
    setChanging(true)
    setError('')
    try {
      await deleteChat(chat.id)
      history.forget(chat.id)
      chatList.removeFromList(chat.id)
      if (selectedChatIdRef.current === chat.id) openChat('')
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
    openChat,
    removeChat,
    streaming: (chatId: string) => !!replies.streams[chatId],
  }
}

type SendMessageContext = {
  history: ReturnType<typeof useChatHistory>
  composer: ReturnType<typeof useChatComposer>
  replies: ReturnType<typeof useReplyStreams>
  chatList: ReturnType<typeof useChatList>
  setChanging: (busy: boolean) => void
  setError: (message: string) => void
  busy: boolean
}

function createPendingReply({ question, mode, choice }: MessageInput): PendingChatReply {
  return {
    question,
    mode: choice ?? mode,
    progress: createObservable<ReplyProgressState>({ answer: '', status: '' }),
  }
}

async function createChatForMessage(
  { history, replies, chatList, setChanging }: SendMessageContext,
  reply: PendingChatReply,
  controller: AbortController
) {
  setChanging(true)
  try {
    const chat = await createChat(controller.signal)
    replies.finishReply(history.id)
    replies.trackReply(chat.id, reply, controller)
    chatList.moveChatToTop(chat)
    history.selectChat(chat.id)
    return chat.id
  } finally {
    setChanging(false)
  }
}

function createMessageSender(context: SendMessageContext): SendMessage {
  const { busy, history, composer, replies, setError } = context
  return async (command) => {
    const input = buildMessageInput(command)
    const { question } = input
    let chatId = history.id
    if (!question || busy || replies.active.current.has(chatId)) return
    const controller = new AbortController()
    const reply = createPendingReply(input)
    replies.trackReply(chatId, reply, controller)
    setError('')
    if (command.kind === 'message') composer.draft.set('')
    try {
      if (!chatId) chatId = await createChatForMessage(context, reply, controller)
      if (controller.signal.aborted) return
      const expectedTurnId = history.turns.at(-1)?.id
      const updated = await streamChatReply(chatId, { ...input, expectedTurnId }, controller.signal, reply.progress.set)
      await refreshChatAfterReply(context, updated)
    } catch (error) {
      if (controller.signal.aborted) return
      await recoverMessage(context, chatId, command, error)
    } finally {
      replies.finishReply(chatId)
    }
  }
}

export type ChatSession = ReturnType<typeof useChatSession>

function resetComposer(composer: SendMessageContext['composer']) {
  composer.setRevision(null)
  composer.setMode('auto')
}

async function recoverMessage(context: SendMessageContext, chatId: string, command: ChatCommand, error: unknown) {
  const { composer, history, setError } = context
  history.forget(chatId)
  if (history.selectedChatIdRef.current !== chatId) return
  if (command.kind === 'message' && !composer.draft.get()) composer.draft.set(command.text)
  if (composer.revision) resetComposer(composer)
  if (chatId) await history.refreshHistory(chatId)
  if (history.selectedChatIdRef.current === chatId) setError(errorMessage(error))
}

async function refreshChatAfterReply({ history, chatList, composer }: SendMessageContext, updated: Chat) {
  const chatId = updated.id
  history.forget(chatId)
  chatList.moveChatToTop(updated)
  if (history.selectedChatIdRef.current !== chatId) return
  await history.refreshHistory(chatId)
  if (history.selectedChatIdRef.current === chatId) resetComposer(composer)
}
