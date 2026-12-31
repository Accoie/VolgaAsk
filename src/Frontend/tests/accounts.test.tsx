import { render } from './render'
import { act, fireEvent, screen, waitFor } from '@testing-library/react'
import { test, vi, expect } from 'vitest'
import AccountManagement from '../src/accounts/AccountManagement'
import type { Account } from '../src/accounts/accountTypes'
import { createDeferred, jsonResponse } from './support'

const admin: Account = { id: 'a', login: 'admin', name: 'Анна', initials: 'А', role: 'Admin', isActive: true }
test('форма создания аккаунта исключает повторную отправку и сохраняет поля после ошибки', async () => {
  const result = createDeferred<Response>()
  const submit = vi.fn(() => result.promise)
  vi.stubGlobal('fetch', async (_: string, init: RequestInit) =>
    init?.method === 'POST' ? submit() : jsonResponse({ items: [], total: 0, page: 1, pageCount: 1 })
  )
  render(<AccountManagement account={admin} />)
  const open = screen.getByRole('button', { name: 'Создать аккаунт' })
  await waitFor(() => expect(open.hasAttribute('disabled')).toBe(false))
  fireEvent.click(open)
  const login = screen.getByLabelText(/^Логин/)
  fireEvent.change(login, { target: { value: 's00001' } })
  fireEvent.change(screen.getByLabelText('Имя'), { target: { value: 'Иван' } })
  fireEvent.change(screen.getByLabelText('Пароль'), { target: { value: 'test-password' } })
  const button = screen.getByRole('button', { name: 'Создать' })
  fireEvent.click(button)
  expect(button.hasAttribute('disabled')).toBe(true)
  fireEvent.submit(button.closest('form')!)
  expect(submit).toHaveBeenCalledOnce()
  await act(async () => result.resolve(new Response('Логин занят', { status: 409 })))
  expect(screen.getByRole('alert').textContent).toBe('Логин занят')
  expect(screen.getByDisplayValue('s00001')).toBe(login)
  expect(button.hasAttribute('disabled')).toBe(false)
})
