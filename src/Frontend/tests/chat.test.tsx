import { TemplateCatalogButton } from '../src/chat/TemplateCatalog'
import { render } from './render'
import { ResourceProvider } from '../src/shared/ResourceProvider'
import { historyLimit } from '../src/chat/chatApi'
import { buildMessageInput } from '../src/chat/chatCommands'
import { act, fireEvent, renderHook, screen, waitFor } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { useChatList } from '../src/chat/useChatList'
import { useChatHistory } from '../src/chat/useChatHistory'
import { useChatSession } from '../src/chat/useChatSession'
import { ChatPage } from '../src/chat/ChatPage'
import { streamChatReply } from '../src/chat/chatStream'
import { DocumentCard } from '../src/chat/DocumentCard'
import { searchDelayMs } from '../src/shared/useResource'
import { maxPollingFailures } from '../src/shared/usePolling'
import { createDeferred, jsonResponse } from './support'

function Chat({ onRender }: { onRender: () => void }) {
  const session = useChatSession(undefined, () => {})
  onRender()
  return (
    <>
      <button onClick={() => session.openChat('other')}>Другой чат</button>
      <ChatPage name="Анна" session={session} />
    </>
  )
}

function beginReply() {
  const response = createDeferred<Response>()
  const started = vi.fn()
  vi.stubGlobal('fetch', async (path: string, options: RequestInit) => {
    if (path === '/api/chats') return jsonResponse({ id: 'first', title: 'Первый' })
    if (path.endsWith('/messages') && options.method === 'POST') {
      started()
      return response.promise
    }
    if (path.includes('/other/messages'))
      return jsonResponse([{ id: 2, question: 'Вопрос', answer: 'Ответ другого чата' }])
    if (path.endsWith('suggestions')) return jsonResponse({ templates: [], documents: [] })
    return jsonResponse([])
  })
  const onRender = vi.fn()
  render(<Chat onRender={onRender} />)
  const input = screen.getByRole('textbox')
  fireEvent.change(input, { target: { value: 'Первое сообщение' } })
  fireEvent.click(screen.getByRole('button', { name: 'Отправить сообщение' }))
  return { input, started, response, onRender }
}

test.each(['', 'Следующий вопрос'])('при обрыве потока сохраняется черновик «%s»', async (draft) => {
  const { started, response, input } = beginReply()
  await waitFor(() => expect(started).toHaveBeenCalledOnce())
  if (draft) fireEvent.change(input, { target: { value: draft } })
  response.reject(new Error('Связь прервана'))
  expect((await screen.findByRole('alert')).textContent).toContain('Связь прервана')
  expect((input as HTMLTextAreaElement).value).toBe(draft || 'Первое сообщение')
})

test('возврат в чат показывает его сообщения сразу, удаление сбрасывает сохранённую историю', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(jsonResponse([{ id: 1, answer: 'Первый ответ' }]))
    .mockResolvedValueOnce(jsonResponse([{ id: 2, answer: 'Другой ответ' }]))
    .mockResolvedValueOnce(jsonResponse([]))
  vi.stubGlobal('fetch', fetch)
  const { result } = renderHook(() => useChatHistory(vi.fn()), { wrapper: ResourceProvider })
  await act(async () => result.current.openHistory('first'))
  await act(async () => result.current.openHistory('second'))

  await act(async () => result.current.openHistory('first'))

  expect(result.current.turns[0]?.answer).toBe('Первый ответ')
  expect(result.current.loading).toBe(false)
  expect(fetch).toHaveBeenCalledTimes(2)
  result.current.forget('first')
  await act(async () => result.current.openHistory('first'))
  expect(result.current.turns).toEqual([])
})

test('завершение старого запроса не заменяет открытый чат', async () => {
  const { started, response } = beginReply()
  await waitFor(() => expect(started).toHaveBeenCalledOnce())
  fireEvent.click(screen.getByText('Другой чат'))
  await screen.findByText('Ответ другого чата')
  await act(async () =>
    response.resolve(new Response('data: {"type":"done","chat":{"id":"first","title":"Первый","updatedAt":"now"}}\n\n'))
  )
  expect(screen.queryByRole('alert')).toBeNull()
  expect(screen.getByText('Ответ другого чата')).toBeTruthy()
})

test('ввод и токены не требуют повторного рендера родительского компонента', async () => {
  const { started, response, input, onRender } = beginReply()
  await waitFor(() => expect(started).toHaveBeenCalledOnce())
  const progress = await screen.findByRole('status', { name: 'Подготовка ответа' })
  fireEvent.animationEnd(screen.getByText('Изучаю запрос'))
  expect(progress.textContent).toBe('Ищу документы')
  let stream!: ReadableStreamDefaultController<Uint8Array>
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      stream = controller
    },
  })
  response.resolve(new Response(body))
  onRender.mockClear()
  fireEvent.change(input, { target: { value: 'Новое сообщение' } })
  stream.enqueue(new TextEncoder().encode('data: {"type":"token","text":"Часть ответа"}\n\n'))
  await screen.findByText('Часть ответа')
  expect(progress.isConnected).toBe(false)
  expect(onRender).not.toHaveBeenCalled()
  await act(async () => stream.close())
})

test.each([
  'data: {',
  'data: {"type":"done"}',
  'data: {"type":"token","text":1}',
  'data: {"type":"token","text":"часть"}',
])('незавершённый или некорректный поток не считается успешным %s', async (line) => {
  vi.stubGlobal('fetch', async () => new Response(line + '\n\n'))
  await expect(
    streamChatReply(
      'first',
      buildMessageInput({ kind: 'message', text: 'Вопрос', mode: 'auto' }),
      new AbortController().signal,
      vi.fn()
    )
  ).rejects.toThrow('Соединение прервано')
})

test('при постоянных ошибках статуса опрос останавливается и доступна ручная проверка', async () => {
  vi.useFakeTimers()
  const fetch = vi.fn(async () => new Response('', { status: 503 }))
  vi.stubGlobal('fetch', fetch)
  render(
    <DocumentCard
      chatId="chat"
      turn={{ fileId: 'doc', question: '', answer: '', reviewState: 'Pending' }}
      busy={false}
      canRevise={false}
      onRevise={vi.fn()}
    />
  )
  await act(async () => {
    await vi.runAllTimersAsync()
  })
  expect(fetch).toHaveBeenCalledTimes(maxPollingFailures)
  expect(screen.queryByRole('status')).toBeNull()
  fetch.mockResolvedValueOnce(jsonResponse({ state: 'Completed', report: 'Готовый отчёт' }))
  fireEvent.click(screen.getByText('Повторить запрос статуса'))
  await act(async () => {
    await vi.runAllTimersAsync()
  })
  expect(screen.getByText('Готовый отчёт')).toBeTruthy()
})

test('история запрашивает сообщения до первого загруженного и скрывает кнопку на последней странице', async () => {
  const turns = Array.from({ length: historyLimit }, (_, index) => ({
    id: index + 2,
    question: `Вопрос ${index + 2}`,
    answer: '',
  }))
  const before: string[] = []
  vi.stubGlobal('fetch', async (path: string) => {
    if (!path.includes('/other/messages')) return jsonResponse([])
    const params = new URL(path, location.href).searchParams
    const cursor = params.get('before')
    if (!cursor) return jsonResponse(turns)
    before.push(cursor)
    return jsonResponse([{ id: 1, question: 'Первое сообщение', answer: '' }])
  })
  render(<Chat onRender={() => {}} />)
  fireEvent.click(screen.getByText('Другой чат'))
  fireEvent.click(await screen.findByText('Предыдущие сообщения'))
  await screen.findByText('Первое сообщение')
  expect(before).toEqual(['2'])
  expect(screen.getAllByText('Вопрос 2')).toHaveLength(1)
  expect(screen.queryByText('Предыдущие сообщения')).toBeNull()
})

test('у готового документа скачивание и доработка доступны без автоматической загрузки файла', () => {
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  const onRevise = vi.fn()
  const turn = { fileId: 'doc', question: '', answer: '', documentTitle: 'Заявление на материальную помощь' }
  render(<DocumentCard chatId="chat" turn={turn} busy={false} canRevise onRevise={onRevise} />)

  expect(screen.getByRole('button', { name: 'Предпросмотр' })).toBeTruthy()
  const download = screen.getByRole('link', { name: 'Скачать DOCX' })
  expect(download.getAttribute('href')).toBe('/api/chats/chat/files/doc')
  expect(download.hasAttribute('download')).toBe(true)
  fireEvent.click(screen.getByRole('button', { name: 'Доработать' }))
  expect(onRevise).toHaveBeenCalledOnce()
  expect(fetch).not.toHaveBeenCalled()
})

test('смена поиска отменяет предыдущую загрузку чатов и игнорирует запоздалый ответ', async () => {
  vi.useFakeTimers()
  const previous = createDeferred<Response>()
  const fetch = vi
    .fn()
    .mockReturnValueOnce(previous.promise)
    .mockResolvedValueOnce(jsonResponse([{ id: 'new' }]))
  vi.stubGlobal('fetch', fetch)
  const { result } = renderHook(useChatList, { wrapper: ResourceProvider })
  await act(async () => {
    await vi.runAllTimersAsync()
  })
  act(() => result.current.setQuery('Новое'))
  expect(fetch.mock.calls[0]?.[1].signal.aborted).toBe(true)
  await act(async () => {
    await vi.runAllTimersAsync()
  })
  await act(async () => previous.resolve(jsonResponse([{ id: 'old' }])))
  expect(result.current.rows.map((row) => row.id)).toEqual(['new'])
  expect(fetch).toHaveBeenCalledTimes(2)
})

test('очистка поиска возвращает список чатов без нового запроса и без удалённого чата', async () => {
  vi.useFakeTimers()
  const chat = { id: 'a', title: 'Документ' }
  const fetch = vi.fn()
    .mockResolvedValueOnce(jsonResponse([chat, { id: 'b', title: 'Вопрос' }]))
    .mockResolvedValueOnce(jsonResponse([chat]))
  vi.stubGlobal('fetch', fetch)
  const { result } = renderHook(useChatList, { wrapper: ResourceProvider })
  await act(() => vi.advanceTimersByTimeAsync(1))
  act(() => result.current.setQuery('Документ'))
  await act(() => vi.advanceTimersByTimeAsync(searchDelayMs + 1))
  expect(result.current.rows).toEqual([chat])

  act(() => result.current.removeFromList(chat.id))
  act(() => result.current.setQuery(''))

  expect(result.current.rows.map((row) => row.id)).toEqual(['b'])
  expect(result.current.loading).toBe(false)
  expect(fetch).toHaveBeenCalledTimes(2)
})

test('каталог открывается без отправки сообщения и передаёт конкретную редакцию бланка', async () => {
  const template = { label: 'Справка', templateId: 'study__v2' }
  const fetch = vi.fn().mockResolvedValue(jsonResponse([template, { label: 'Заявление', templateId: 'other' }]))
  vi.stubGlobal('fetch', fetch)
  const send = vi.fn()
  render(<TemplateCatalogButton send={send} busy={false} />)
  expect(fetch).not.toHaveBeenCalled()
  fireEvent.click(screen.getByText('Все шаблоны документов'))
  const search = await screen.findByRole('searchbox')
  fireEvent.change(search, { target: { value: 'справ' } })
  expect(screen.queryByText('Заявление')).toBeNull()
  expect(send).not.toHaveBeenCalled()
  fireEvent.click(screen.getByText('Справка'))
  expect(buildMessageInput(send.mock.calls[0]![0])).toEqual({
    question: template.label, mode: 'document', selectedTemplateId: template.templateId,
  })
})

test.each(['Заявление', 'О чём говорится в документе «Устав»?'])(
  'показывает подсказку «%s» и индикатор до завершения создания чата',
  async (text) => {
    const creation = createDeferred<Response>()
    vi.stubGlobal('fetch', async (path: string) => {
      if (path.endsWith('/suggestions')) return jsonResponse({ templates: ['Заявление'], documents: ['Устав'] })
      if (path === '/api/chats') return creation.promise
      return jsonResponse([])
    })
    render(<Chat onRender={vi.fn()} />)
    fireEvent.click(await screen.findByText(text))
    fireEvent.click(screen.getByRole('button', { name: 'Отправить сообщение' }))

    expect(screen.getByText(text)).toBeTruthy()
    expect(screen.getByRole('status', { name: 'Подготовка ответа' })).toBeTruthy()

    creation.reject(new Error('Не удалось создать чат'))
    await screen.findByRole('alert')
    expect(screen.queryByRole('status', { name: 'Подготовка ответа' })).toBeNull()
    expect((screen.getByRole('textbox') as HTMLTextAreaElement).value).toBe(text)
  }
)
