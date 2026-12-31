import { render } from './render'
import { act, fireEvent, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { DocumentPreview } from '../src/documents/DocumentPreview'
import { KnowledgeBase } from '../src/documents/KnowledgeBase'
import { createDeferred, jsonResponse } from './support'

const page = {
  libraryCount: 1,
  portalCount: 0,
  hasPending: false,
  items: [
    {
      id: 'old',
      fromPortal: false,
      status: 'ready',
      title: 'Старый документ',
      filename: 'file.pdf',
      targetTitles: [],
    },
  ],
}

test('при ошибке новой вкладки документы старой вкладки не возвращаются, повтор обновляет только выбранную вкладку', async () => {
  vi.useFakeTimers()
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      disconnect() {}
    }
  )
  const pending = createDeferred<Response>()
  const fetch = vi.fn().mockResolvedValueOnce(jsonResponse(page)).mockReturnValueOnce(pending.promise)
  vi.stubGlobal('fetch', fetch)
  render(<KnowledgeBase storageKey="user" />)
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1)
  })
  expect(screen.getAllByText('Старый документ').length).toBeGreaterThan(0)
  fireEvent.click(screen.getByRole('button', { name: /С портала/ }))
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1)
  })
  expect(screen.queryByText('Старый документ')).toBeNull()
  await act(async () => pending.resolve(new Response('Недостаточно прав', { status: 403 })))
  await act(() => vi.advanceTimersByTimeAsync(1))
  expect(screen.queryByText('Старый документ')).toBeNull()
  expect(fetch).toHaveBeenCalledTimes(2)
  fetch.mockResolvedValueOnce(jsonResponse({ ...page, items: [] }))
  fireEvent.click(screen.getByText('Повторить'))
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1)
  })
  expect(screen.getByText('Нет новых документов с портала.')).toBeTruthy()
  expect(fetch.mock.lastCall?.[0]).toContain('section=portal')
})

test('новая версия остаётся предложением до нажатия кнопки обновления', async () => {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      disconnect() {}
    }
  )
  const item = { ...page.items[0], catalogDocumentId: 'entry', updateChecksum: 'new' }
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(jsonResponse({ ...page, items: [item] }))
    .mockResolvedValueOnce(jsonResponse({ id: 'candidate' }))
    .mockResolvedValue(jsonResponse(page))
  vi.stubGlobal('fetch', fetch)
  render(<KnowledgeBase storageKey="updates" />)
  const update = await screen.findByRole('button', { name: 'Обновить' })
  expect(fetch).toHaveBeenCalledTimes(1)
  await act(async () => fireEvent.click(update))
  const request = fetch.mock.calls[1]
  if (!request) throw new Error('Запрос обновления не отправлен')
  expect(request[0]).toContain('kb/import')
  expect(JSON.parse(request[1].body)).toEqual({
    catalogDocumentId: 'entry',
    replacesId: 'old',
    expectedChecksum: 'new',
  })
})

test('после конфликта карточка получает новую редакцию без повторной отправки', async () => {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      disconnect() {}
    }
  )
  const version = (updateChecksum: string) =>
    jsonResponse({
      ...page,
      items: [{ ...page.items[0], catalogDocumentId: 'entry', updateChecksum }],
    })
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(version('v2'))
    .mockResolvedValueOnce(new Response('Документ на портале изменился.', { status: 409 }))
    .mockResolvedValueOnce(version('v3'))
    .mockResolvedValueOnce(jsonResponse({ id: 'candidate' }))
    .mockResolvedValueOnce(jsonResponse(page))
  vi.stubGlobal('fetch', fetch)
  render(<KnowledgeBase storageKey="conflict" />)
  fireEvent.click(await screen.findByRole('button', { name: 'Обновить' }))
  expect(await screen.findByText('Документ на портале изменился.')).toBeTruthy()
  const retry = await screen.findByRole('button', { name: 'Обновить' })
  expect(fetch).toHaveBeenCalledTimes(3)
  await act(async () => fireEvent.click(retry))
  expect(JSON.parse(fetch.mock.calls[3]?.[1].body).expectedChecksum).toBe('v3')
})

test('проверка портала обновляет список документов', async () => {
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(jsonResponse({ ...page, items: [] }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(jsonResponse({ ...page, portalCount: 2, items: [] }))
  vi.stubGlobal('fetch', fetch)
  render(<KnowledgeBase storageKey="check-portal" />)
  await screen.findByText('0')
  const sync = screen.getByRole('button', { name: 'Проверить портал' })
  expect(sync.textContent).toBe('')
  fireEvent.click(sync)
  expect(sync.getAttribute('aria-busy')).toBe('true')
  expect(await screen.findByText('2')).toBeTruthy()
  expect(sync.getAttribute('aria-busy')).toBe('false')
  expect(fetch.mock.calls[1]?.[0]).toContain('kb/catalog/refresh')
  expect(fetch.mock.calls[1]?.[1].method).toBe('POST')
})

test('после смены документа превью не показывает текст предыдущего файла', async () => {
  const next = createDeferred<Response>()
  const fetch = vi.fn().mockResolvedValueOnce(new Response('Первый текст')).mockReturnValueOnce(next.promise)
  vi.stubGlobal('fetch', fetch)
  const props = { title: 'Документ', format: 'text' as const, onClose: vi.fn() }
  const { rerender } = render(<DocumentPreview {...props} path="first" />)
  await screen.findByText('Первый текст')

  rerender(<DocumentPreview {...props} path="second" />)
  expect(screen.queryByText('Первый текст')).toBeNull()
  await act(async () => next.resolve(new Response('Второй текст')))
  await screen.findByText('Второй текст')
})
