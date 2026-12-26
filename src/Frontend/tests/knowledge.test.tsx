import { act, fireEvent, render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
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
    await vi.runAllTimersAsync()
  })
  expect(screen.getAllByText('Старый документ').length).toBeGreaterThan(0)
  fireEvent.click(screen.getByRole('button', { name: /С портала/ }))
  await act(async () => {
    await vi.runAllTimersAsync()
  })
  expect(screen.queryByText('Старый документ')).toBeNull()
  await act(async () => pending.resolve(new Response('Недостаточно прав', { status: 403 })))
  expect(screen.queryByText('Старый документ')).toBeNull()
  expect(fetch).toHaveBeenCalledTimes(2)
  fetch.mockResolvedValueOnce(jsonResponse({ ...page, items: [] }))
  fireEvent.click(screen.getByText('Повторить'))
  await act(async () => {
    await vi.runAllTimersAsync()
  })
  expect(screen.getByText('Нет новых документов с портала.')).toBeTruthy()
  expect(fetch.mock.lastCall?.[0]).toContain('section=portal')
})

test('новая версия остаётся предложением до нажатия кнопки обновления', async () => {
  vi.stubGlobal('ResizeObserver', class {
    observe() {}
    disconnect() {}
  })
  const item = { ...page.items[0], catalogDocumentId: 'entry', updateChecksum: 'new' }
  const fetch = vi.fn()
    .mockResolvedValueOnce(jsonResponse({ ...page, items: [item] }))
    .mockResolvedValueOnce(jsonResponse({ id: 'candidate' }))
    .mockResolvedValue(jsonResponse(page))
  vi.stubGlobal('fetch', fetch)
  render(<KnowledgeBase storageKey="updates" />)
  const update = await screen.findByRole('button', { name: 'Обновить' })
  expect(fetch).toHaveBeenCalledTimes(1)
  await act(async () => fireEvent.click(update))
  const request = fetch.mock.calls[1]
  if (!request) throw new Error("Запрос обновления не отправлен")
  expect(request[0]).toContain('kb/import')
  expect(JSON.parse(request[1].body)).toEqual({
    catalogDocumentId: 'entry', replacesId: 'old', expectedChecksum: 'new',
  })
})
