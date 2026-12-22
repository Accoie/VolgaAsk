import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react'
import { test, expect, vi } from 'vitest'
import TemplateEditor from '../src/templates/TemplateEditor'
import type { EditorData } from '../src/templates/templateTypes'
import { useDocumentEdits } from '../src/templates/editor/useDocumentEdits'
import { useFieldLibrary } from '../src/templates/editor/useFieldLibrary'
import { paragraphs } from '../src/templates/editor/documentEdits'
import { difference, rowText } from '../src/templates/editor/wordText'
import { decorateFields } from '../src/templates/editor/fieldDecoration'
import { readSelection } from '../src/templates/editor/wordSelection'
import { deferred, json } from './support'

const shared = { key: 'name', type: 'string', required: true, label: 'Имя', question: 'Общий вопрос' } as const
const initial: EditorData = {
  id: 'form',
  title: 'Заявление',
  filename: 'file.docx',
  revision: 1,
  profile_sources: [],
  blocks: [{ text: '{{ name }}' }],
  components: [{ ...shared, question: 'Локальный вопрос' }],
  library_components: [shared],
}

test('редактор блокирует правки при публикации и сохраняет черновик при ошибке', async () => {
  const publication = deferred<Response>()
  const close = vi.fn()
  vi.stubGlobal('fetch', (path: string) => (path.endsWith('publish') ? publication.promise : new Response()))
  render(<TemplateEditor initial={initial} storageKey="test" close={close} />)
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

test('после удаления поля из документа локальный вопрос не перезаписывает библиотеку', async () => {
  const save = vi.fn(async (_path: string, _options: RequestInit) => json({ ...shared, label: 'Новое название' }))
  vi.stubGlobal('fetch', (path: string, options: RequestInit) =>
    path.endsWith('/layout') ? new Response() : save(path, options)
  )
  const { result } = renderHook(() => {
    const edits = useDocumentEdits(initial, null, showError)
    const library = useFieldLibrary(initial, null)
    return { ...library, edits }
  })
  act(() => result.current.edit({ scope: 'template', key: 'name' }))
  await act(() => result.current.saveField({ ...shared, question: 'Только в шаблоне' }))
  act(() => result.current.edits.applyDocumentEdit({ paragraph: 0, start: 0, end: 10, text: '', deleteParagraph: true }))
  expect(result.current.edits.usedComponentKeys.has(shared.key)).toBe(false)
  expect(save).not.toHaveBeenCalled()
  act(() => result.current.edit({ scope: 'library', key: 'name' }))
  const field = result.current.selectedField
  if (!field) throw new Error('Компонент отсутствует')
  expect(field.question).toBe(shared.question)
  await act(() => result.current.saveField({ ...field, label: 'Новое название' }))
  expect(save).toHaveBeenCalledWith(
    '/api/templates/components/name',
    expect.objectContaining({ method: 'PUT', body: expect.stringContaining(shared.question) })
  )
  expect(result.current.local.get('name')?.question).toBe('Только в шаблоне')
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
    const span = readSelection(document.body)
    if (!span) throw new Error('Нет выделения')
    const result = paragraphs([{ text: rowText(row) }], [{ ...span, text: '', component: 'date' }])
    expect(result).toEqual([{ text: '🎓 {{ name }} {{ date }}' }])
  } finally {
    row.remove()
  }
})

test('замена текста сохраняет соседние символы и границы абзаца', () => {
  const text = 'До 🎓 и после'
  const updated = 'До учёбы и после'
  const edit = { paragraph: 0, ...difference(text, updated) }
  expect(paragraphs([{ text }], [edit])).toEqual([{ text: updated }])
})
