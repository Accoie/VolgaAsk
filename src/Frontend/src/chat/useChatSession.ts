import { useEffect, useRef, useState } from 'react'
import { api, errorMessage, post, type Chat, type Turn } from '../shared/api'
import { streamReply, type SendMessage } from './chatStream'
import { useComposer } from './ChatComposer'
import type { Example } from './ChatWelcome'
import { useChatList } from './useChatList'
import { useChatHistory } from './useChatHistory'

type Reply = { turn: Turn; status: string }

function useReplies() {
  const [streams, setStreams] = useState<Record<string, Reply>>({})
  const active = useRef(new Map<string, AbortController>())
  useEffect(() => {
    const requests = active.current
    return () => { for (const controller of requests.values()) controller.abort() }
  }, [])

  function finish(id: string) {
    active.current.delete(id)
    setStreams(current => {
      const next = { ...current }
      delete next[id]
      return next
    })
  }

  function update(id: string, question: string, answer = '', status = '') {
    setStreams(current => ({ ...current, [id]: { turn: { question, answer }, status } }))
  }
  return { active: active.current, streams, update, finish }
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
    history.select(chatId)
    void history.load(chatId, undefined, true)
  }

  async function removeChat(chat: Chat) {
    if (busy || replies.active.has(chat.id)) return
    setChanging(true)
    setError('')
    try {
      await api(`chats/${chat.id}`, { method: 'DELETE' })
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
  return { history, composer, chatList, loading, busy, pending, error, send, open, removeChat,
    streaming: (chatId: string) => !!replies.streams[chatId] }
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
    const chat = await api<Chat>('chats', { ...post(), signal: controller.signal })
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
  return async (question, choice, mode = composer.mode, selectedTemplateId) => {
    let chatId = history.id
    if (!question || busy || replies.active.has(chatId)) return
    const controller = new AbortController()
    setError('')
    if (!choice) composer.setDraft('')
    try {
      if (!chatId) chatId = await startChat(context, controller)
      if (controller.signal.aborted) return
      replies.active.set(chatId, controller)
      replies.update(chatId, question)
      const input = choice ? { question, mode: 'auto' as const, choice } : { question, mode, selectedTemplateId, reviseFile: composer.revision?.fileId }
      const updated = await streamReply(chatId, input, controller.signal, ({ answer, status }) => {
        replies.update(chatId, question, answer, status)
      })
      chatList.promote(updated)
      if (history.selected.current !== chatId) return
      await history.load(chatId)
      if (history.selected.current === chatId) {
        composer.setRevision(null)
        composer.setMode('auto')
      }
    } catch (error) {
      if (controller.signal.aborted || history.selected.current !== chatId) return
      if (choice || mode === 'confirm' || mode === 'select') await history.load(chatId)
      else composer.setDraft(question)
      if (history.selected.current === chatId) setError(errorMessage(error))
    } finally {
      replies.finish(chatId)
    }
  }
}

export type ChatSession = ReturnType<typeof useChatSession>
