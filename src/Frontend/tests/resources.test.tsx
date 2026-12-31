import { act, render, renderHook, screen } from '@testing-library/react'
import { usePolling } from '../src/shared/usePolling'
import { expect, test, vi } from 'vitest'
import { ResourceProvider } from '../src/shared/ResourceProvider'
import { freshnessMs } from '../src/shared/queryClient'
import { useResource } from '../src/shared/useResource'
import { createDeferred, jsonResponse } from './support'

function Profile() {
  const { value, loading } = useResource<{ name: string }>('auth/profile', 'profile')
  return <p>{loading ? 'Загрузка' : value?.name}</p>
}

async function runRequests() {
  await act(() => vi.advanceTimersByTimeAsync(1))
}

test('после изменения документа обновляются и ранее открытые выборки базы знаний', async () => {
  vi.useFakeTimers()
  const load = vi.fn().mockResolvedValueOnce('До изменения').mockResolvedValue('После изменения')
  const view = renderHook((path: string) => usePolling({ path, group: 'knowledge', load }), {
    initialProps: 'library', wrapper: ResourceProvider
  })
  await runRequests()
  expect(view.result.current.value).toBe('До изменения')
  view.rerender('portal')
  await runRequests()
  act(() => view.result.current.reload())
  await runRequests()

  view.rerender('library')
  await runRequests()
  expect(view.result.current.value).toBe('После изменения')
  expect(load).toHaveBeenCalledTimes(4)
})

test('одновременные подписчики и повторное открытие профиля используют один запрос', async () => {
  vi.useFakeTimers()
  const fetch = vi.fn().mockResolvedValueOnce(jsonResponse({ name: 'Анна' }))
  vi.stubGlobal('fetch', fetch)
  const view = render(<ResourceProvider><Profile /><Profile /></ResourceProvider>)
  await runRequests()
  expect(screen.getAllByText('Анна')).toHaveLength(2)

  view.rerender(<ResourceProvider>{null}</ResourceProvider>)
  view.rerender(<ResourceProvider><Profile /></ResourceProvider>)

  expect(screen.getByText('Анна')).toBeTruthy()
  await runRequests()
  expect(fetch).toHaveBeenCalledOnce()
})

test('при обновлении устаревшего профиля остаются видны данные до получения ответа', async () => {
  vi.useFakeTimers()
  const update = createDeferred<Response>()
  const fetch = vi.fn().mockResolvedValueOnce(jsonResponse({ name: 'Анна' })).mockReturnValueOnce(update.promise)
  vi.stubGlobal('fetch', fetch)
  const view = render(<ResourceProvider><Profile /></ResourceProvider>)
  await runRequests()
  view.rerender(<ResourceProvider>{null}</ResourceProvider>)
  vi.advanceTimersByTime(freshnessMs)

  view.rerender(<ResourceProvider><Profile /></ResourceProvider>)
  await runRequests()

  expect(fetch).toHaveBeenCalledTimes(2)
  expect(screen.getByText('Анна')).toBeTruthy()
  await act(async () => update.resolve(jsonResponse({ name: 'Анна Иванова' })))
  await runRequests()
  expect(screen.getByText('Анна Иванова')).toBeTruthy()
})

test('после смены аккаунта данные предыдущего профиля не отображаются', async () => {
  vi.useFakeTimers()
  const fetch = vi.fn()
    .mockResolvedValueOnce(jsonResponse({ name: 'Анна' }))
    .mockResolvedValueOnce(jsonResponse({ name: 'Елена' }))
  vi.stubGlobal('fetch', fetch)
  const view = render(<ResourceProvider key="first"><Profile /></ResourceProvider>)
  await runRequests()
  expect(screen.getByText('Анна')).toBeTruthy()

  view.rerender(<ResourceProvider key="second"><Profile /></ResourceProvider>)

  expect(screen.queryByText('Анна')).toBeNull()
  await runRequests()
  expect(screen.getByText('Елена')).toBeTruthy()
})
