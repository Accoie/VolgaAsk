import { render } from './render'
import { ResourceProvider } from '../src/shared/ResourceProvider'
import { act, fireEvent, renderHook, screen, waitFor } from '@testing-library/react'
import { test, expect, vi } from 'vitest'
import { FieldPanel } from '../src/templates/FieldPanel'
import TemplateEditor from '../src/templates/TemplateEditor'
import type { TemplateEditorData } from '../src/templates/templateTypes'
import { useDocumentEdits } from '../src/templates/editor/useDocumentEdits'
import { useFieldLibrary } from '../src/templates/editor/useFieldLibrary'
import { applyParagraphEdits } from '../src/templates/editor/documentEdits'
import { findTextChange, readParagraphText } from '../src/templates/editor/wordText'
import { decorateFields } from '../src/templates/editor/fieldDecoration'
import { readWordSelection } from '../src/templates/editor/wordSelection'
import { createDeferred, jsonResponse } from './support'

const shared = { key: 'name', type: 'string', required: true, label: 'Имя', description: 'Общее пояснение' } as const
const initial: TemplateEditorData = {
  id: 'form',
  title: 'Заявление',
  filename: 'file.docx',
  revision: 1,
  profile_sources: [],
  blocks: [{ text: '{{ name }}' }],
  components: [{ ...shared, description: 'Локальное пояснение' }],
  library_components: [shared],
}

function TestFieldPanel({ bound = true }: { bound?: boolean }) {
  const library = useFieldLibrary(initial, null)
  return <FieldPanel library={library} sources={[]} usedComponentKeys={new Set(bound ? [shared.key] : [])} />
}

test('свёрнутые ограничения сохраняют значения при создании поля', async () => {
  const save = vi.fn<(path: string, options: RequestInit) => Promise<Response>>(async () => jsonResponse(shared))
  vi.stubGlobal('fetch', save)
  render(<TestFieldPanel />)
  fireEvent.click(screen.getByText('Добавить поле'))
  fireEvent.change(screen.getByLabelText('Название поля'), { target: { value: 'Серия' } })
  const summary = screen.getByText('Ограничения')
  expect(summary.closest('details')?.open).toBe(false)
  fireEvent.click(summary)
  fireEvent.change(screen.getByLabelText('Минимум символов'), { target: { value: '4' } })
  fireEvent.click(summary)
  expect(summary.closest('details')?.open).toBe(false)
  fireEvent.click(screen.getByText('Создать в библиотеке'))
  await screen.findByText('Поля документа')
  expect(JSON.parse(String(save.mock.calls[0]?.[1].body)).constraints.min).toBe(4)
})

test('обязательные варианты выбора видны сразу', () => {
  render(<TestFieldPanel />)
  fireEvent.click(screen.getByText('Добавить поле'))
  fireEvent.change(screen.getByLabelText('Тип поля'), { target: { value: 'choice' } })
  expect(screen.getByLabelText(/Варианты/).closest('details')).toBeNull()
})

test('черновики шаблона и библиотеки не смешиваются при переключении и сохранении', async () => {
  const save = vi.fn<(path: string, options: RequestInit) => Promise<Response>>(async () =>
    jsonResponse({ ...shared, description: 'Обновлено' })
  )
  vi.stubGlobal('fetch', save)
  render(<TestFieldPanel />)
  const description = () => screen.getByLabelText(/Пояснение к полю/) as HTMLInputElement
  fireEvent.click(screen.getByText('Свои настройки'))
  expect(description().value).toBe('Локальное пояснение')
  fireEvent.change(description(), { target: { value: 'Только здесь' } })
  fireEvent.click(screen.getByRole('button', { name: 'Библиотека' }))
  expect(description().value).toBe(shared.description)
  fireEvent.change(description(), { target: { value: 'Обновлено' } })
  fireEvent.click(screen.getByRole('button', { name: 'Этот шаблон' }))
  expect(description().value).toBe('Только здесь')
  fireEvent.click(screen.getByText('Применить к шаблону'))
  await screen.findByText('Сохранить в библиотеке')
  expect(save).not.toHaveBeenCalled()
  expect(description().value).toBe('Обновлено')
  fireEvent.click(screen.getByText('Сохранить в библиотеке'))
  await screen.findByText('Поля документа')
  expect(save).toHaveBeenCalledTimes(1)
  expect(JSON.parse(String(save.mock.calls[0]?.[1].body)).description).toBe('Обновлено')
  fireEvent.click(screen.getByText('Свои настройки'))
  expect(description().value).toBe('Только здесь')
  fireEvent.click(screen.getByText('Вернуть настройки библиотеки'))
  expect(description().value).toBe('Обновлено')
  fireEvent.click(screen.getByText('Применить к шаблону'))
  await screen.findByText('Из библиотеки')
  expect(save).toHaveBeenCalledTimes(1)
})

test('поле вне документа можно редактировать только в библиотеке', () => {
  render(<TestFieldPanel bound={false} />)
  fireEvent.click(screen.getByRole('button', { name: /Настроить поле/ }))
  const local = screen.getByRole('button', { name: 'Этот шаблон' }) as HTMLButtonElement
  expect(local.disabled).toBe(true)
  expect(screen.getByRole('button', { name: 'Библиотека' }).getAttribute('aria-pressed')).toBe('true')
})

test('редактор блокирует правки при публикации и сохраняет черновик при ошибке', async () => {
  const publication = createDeferred<Response>()
  const close = vi.fn()
  vi.stubGlobal('fetch', (path: string) => (path.endsWith('publish') ? publication.promise : new Response()))
  render(<TemplateEditor initial={initial} storageKey="test" onClose={close} />)
  const title = screen.getByLabelText('Название шаблона') as HTMLInputElement
  fireEvent.change(title, { target: { value: 'Изменённый заголовок' } })
  fireEvent.click(screen.getByRole('button', { name: 'Опубликовать' }))
  expect(title.disabled).toBe(true)
  expect(screen.getByText('Поля документа').closest('[inert]')).toBeTruthy()
  publication.reject(new Error('Ошибка сохранения'))
  await screen.findByRole('alert')
  expect(title.disabled).toBe(false)
  expect(sessionStorage.getItem('test.draft.form.1')).toContain('Изменённый заголовок')
  expect(close).not.toHaveBeenCalled()
})

test('после удаления поля из документа локальное пояснение не перезаписывает библиотеку', async () => {
  const save = vi.fn<(path: string, options: RequestInit) => Promise<Response>>(async () =>
    jsonResponse({ ...shared, label: 'Новое название' })
  )
  vi.stubGlobal('fetch', (path: string, options: RequestInit) =>
    path.endsWith('/layout') ? new Response() : save(path, options)
  )
  const { result } = renderHook(() => {
    const edits = useDocumentEdits(initial, null, showError)
    const library = useFieldLibrary(initial, null)
    return { ...library, edits }
  }, { wrapper: ResourceProvider })
  act(() => result.current.selectFieldTarget({ scope: 'template', key: 'name' }))
  await act(() => result.current.saveField({ ...shared, description: 'Только в шаблоне' }))
  act(() =>
    result.current.edits.applyDocumentEdit({ paragraph: 0, start: 0, end: 10, text: '', deleteParagraph: true })
  )
  expect(result.current.edits.usedComponentKeys.has(shared.key)).toBe(false)
  expect(save).not.toHaveBeenCalled()
  act(() => result.current.selectFieldTarget({ scope: 'library', key: 'name' }))
  const field = result.current.selectedField
  if (!field) throw new Error('Компонент отсутствует')
  expect(field.description).toBe(shared.description)
  await act(() => result.current.saveField({ ...field, label: 'Новое название' }))
  expect(save).toHaveBeenCalledWith(
    '/api/templates/components/name',
    expect.objectContaining({ method: 'PUT', body: expect.stringContaining(shared.description) })
  )
  expect(result.current.local.get('name')?.description).toBe('Только в шаблоне')
})

test('отмена и повтор восстанавливают поле, удалённое из абзаца', async () => {
  vi.stubGlobal('fetch', async () => new Response())
  const { result } = renderHook(() => useDocumentEdits(initial, null, showError))
  const labels = new Map([[shared.key, shared.label]])
  act(() => result.current.applyDocumentEdit({ paragraph: 0, start: 0, end: 10, text: '', deleteParagraph: true }))
  expect(result.current.usedComponentKeys.size).toBe(0)
  act(() => result.current.restoreHistoryPosition(0, labels))
  expect(result.current.usedComponentKeys.has(shared.key)).toBe(true)
  act(() => result.current.restoreHistoryPosition(1, labels))
  await waitFor(() => expect(result.current.layout?.blocks).toEqual(['']))
})
function showError(message: string) {
  if (message) throw new Error(message)
}

test('выделение после маркера учитывает длину ключа и символы за пределами BMP', () => {
  const row = document.createElement('p')
  row.dataset.paragraph = '0'
  Object.defineProperty(row, 'isContentEditable', { value: true })
  row.textContent = '🎓 {{ name }} дата'
  document.body.append(row)
  try {
    decorateFields(row, new Map([['name', 'ФИО']]))
    const last = row.lastChild!
    const range = document.createRange()
    range.setStart(last, 1)
    range.setEnd(last, 5)
    const selection = document.getSelection()!
    selection.removeAllRanges()
    selection.addRange(range)
    const span = readWordSelection(document.body)
    if (!span) throw new Error('Нет выделения')
    const result = applyParagraphEdits([{ text: readParagraphText(row) }], [{ ...span, text: '', component: 'date' }])
    expect(result).toEqual([{ text: '🎓 {{ name }} {{ date }}' }])
  } finally {
    row.remove()
  }
})

test('замена текста сохраняет соседние символы и границы абзаца', () => {
  const text = 'До 🎓 и после'
  const updated = 'До учёбы и после'
  const edit = { paragraph: 0, ...findTextChange(text, updated) }
  expect(applyParagraphEdits([{ text }], [edit])).toEqual([{ text: updated }])
})
