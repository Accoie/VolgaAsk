import { ApplicationDraftProvider, useApplicationDrafts } from '../src/recognition/ApplicationDrafts'
import { render } from './render'
import { ResourceProvider } from '../src/shared/ResourceProvider'
import { useState } from 'react'
import { act, fireEvent, renderHook, screen, waitFor } from '@testing-library/react'
import { expect, vi, test } from 'vitest'
import { useApplicationArchive } from '../src/recognition/useApplicationArchive'
import { ApplicationReview } from '../src/recognition/ApplicationReview'
import type { PendingApplication, FieldExtraction } from '../src/recognition/recognitionTypes'
import { createDeferred, jsonResponse } from './support'

function archivePage(id: string) {
  const response = jsonResponse([{ id, title: 'Справка', createdAt: '2026-01-01' }])
  response.headers.set('X-Total-Count', '400')
  return response
}

test('поиск загружает одну страницу и запрашивает следующую только по действию сотрудника', async () => {
  vi.useFakeTimers()
  const fetch = vi.fn<(path: string) => Promise<Response>>(async () => archivePage('first'))
  vi.stubGlobal('fetch', fetch)
  const { result, rerender } = renderHook((query) => useApplicationArchive(query, true), { wrapper: ResourceProvider, initialProps: 'Ив' })
  rerender('Иван')
  await act(async () => {
    await vi.runAllTimersAsync()
  })
  expect(fetch).toHaveBeenCalledOnce()
  expect(new URL(fetch.mock.calls[0]![0], location.href).searchParams.get('search')).toBe('Иван')
  expect(result.current.hasNextPage).toBe(true)
  fetch.mockResolvedValueOnce(archivePage('second'))
  act(() => result.current.loadMore())
  await act(async () => {
    await vi.runAllTimersAsync()
  })
  expect(result.current.records.map((row) => row.id)).toEqual(['first', 'second'])
})

test('поздний ответ по старому поиску не заменяет актуальные результаты', async () => {
  vi.useFakeTimers()
  const slow = createDeferred<Response>()
  const fetch = vi.fn().mockReturnValueOnce(slow.promise).mockResolvedValueOnce(archivePage('new'))
  vi.stubGlobal('fetch', fetch)
  const { result, rerender } = renderHook((query) => useApplicationArchive(query, true), { wrapper: ResourceProvider, initialProps: '' })
  await act(async () => {
    await vi.runAllTimersAsync()
  })
  rerender('Новое')
  await act(async () => {
    await vi.runAllTimersAsync()
  })
  await act(async () => slow.resolve(archivePage('old')))
  expect(result.current.records.map((row) => row.id)).toEqual(['new'])
})

const extracted: FieldExtraction = {
  template_id: 'first',
  revision: 1,
  values: { name: 'Анна' },
  errors: {},
  notice: '',
  fields: [{ key: 'name', label: 'Имя', required: true, type: 'string', options: [] }],
}
const initial: PendingApplication = {
  id: 'draft',
  file: new File(['Анна'], 'form.txt'),
  createdAt: '2026-01-01',
  notice: '',
  extracted,
  templates: [
    { id: 'first', title: 'Справка', revision: 1 },
    { id: 'second', title: 'Заявление', revision: 1 },
  ],
  blocks: [{ text: 'Анна', corners: [] }],
}

function DraftList() {
  const drafts = useApplicationDrafts()
  return <>
    <button onClick={() => drafts.add(initial)}>Добавить</button>
    {drafts.rows.map((draft) => <p key={draft.id}>{draft.file?.name}</p>)}
  </>
}

test('черновик сохраняется между разделами только в текущем сеансе', () => {
  const view = render(<ApplicationDraftProvider><DraftList /></ApplicationDraftProvider>)
  fireEvent.click(screen.getByText('Добавить'))
  view.rerender(<ApplicationDraftProvider>{null}</ApplicationDraftProvider>)
  view.rerender(<ApplicationDraftProvider><DraftList /></ApplicationDraftProvider>)
  expect(screen.queryByText('form.txt')).not.toBeNull()
  view.rerender(<ApplicationDraftProvider key="next"><DraftList /></ApplicationDraftProvider>)
  expect(screen.queryByText('form.txt')).toBeNull()
})

function Review() {
  const [application, setApplication] = useState(initial)
  return (
    <ApplicationReview
      application={application}
      onUpdateFields={(extracted) => setApplication({ ...application, extracted })}
      onSaved={vi.fn()}
    />
  )
}

test('после ручной правки сотрудник должен снова проверить заявление', async () => {
  vi.stubGlobal('fetch', async () => jsonResponse(extracted))
  render(<Review />)
  const check = screen.getByRole('checkbox') as HTMLInputElement
  const save = screen.getByText('Сохранить заявление') as HTMLButtonElement
  fireEvent.click(check)
  await waitFor(() => expect(save.disabled).toBe(false))
  fireEvent.change(screen.getByLabelText('Имя'), { target: { value: 'Ольга' } })
  expect(check.checked).toBe(false)
  expect(save.disabled).toBe(true)
})

test('пока шаблон распознаётся, повторный выбор заблокирован, при сбое восстанавливается предыдущий', async () => {
  const pending = createDeferred<Response>()
  vi.stubGlobal('fetch', () => pending.promise)
  render(<Review />)
  const select = screen.getByRole('combobox') as HTMLSelectElement
  fireEvent.change(select, { target: { value: 'second' } })
  expect(select.disabled).toBe(true)
  expect(screen.queryByLabelText('Имя')).toBeNull()
  pending.reject(new Error('Сервис недоступен'))
  await screen.findByRole('alert')
  expect(select.value).toBe('first')
  expect(screen.getByDisplayValue('Анна')).toBeTruthy()
})
