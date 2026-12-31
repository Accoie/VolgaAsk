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

  function startReply(id: string, input: MessageInput) {
    const { question, mode, choice } = input
    const progress = createObservable<ReplyProgressState>({ answer: '', status: '' })
    setStreams((current) => ({ ...current, [id]: { question, mode: choice ?? mode, progress } }))
    return progress.set
  }
  return { active, streams, startReply, finishReply }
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

async function createChatForMessage(
  { history, replies, chatList, setChanging }: SendMessageContext,
  controller: AbortController
) {
  setChanging(true)
  replies.active.current.set('', controller)
  try {
    const chat = await createChat(controller.signal)
    chatList.moveChatToTop(chat)
    history.selectChat(chat.id)
    return chat.id
  } finally {
    replies.active.current.delete('')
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
    setError('')
    if (command.kind === 'message') composer.draft.set('')
    try {
      if (!chatId) chatId = await createChatForMessage(context, controller)
      if (controller.signal.aborted) return
      await receiveReply(context, chatId, input, controller)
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

async function receiveReply(
  { history, replies, chatList, composer }: SendMessageContext,
  chatId: string,
  input: MessageInput,
  controller: AbortController
) {
  replies.active.current.set(chatId, controller)
  const onProgress = replies.startReply(chatId, input)
  const expectedTurnId = history.turns.at(-1)?.id
  const updated = await streamChatReply(chatId, { ...input, expectedTurnId }, controller.signal, onProgress)
  history.forget(chatId)
  chatList.moveChatToTop(updated)
  if (history.selectedChatIdRef.current !== chatId) return
  await history.refreshHistory(chatId)
  if (history.selectedChatIdRef.current === chatId) resetComposer(composer)
}
