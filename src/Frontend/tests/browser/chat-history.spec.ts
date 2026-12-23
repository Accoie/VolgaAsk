import { expect, test } from '@playwright/test'
import { mockStaffWorkspace } from './staff'

test('поиск сохраняет рамку, подтверждение удаления закрывается до ответа сервера', async ({ page }) => {
  await mockStaffWorkspace(page)
  const chat = { id: 'one', title: 'Смена ФИО' }
  await page.route('**/api/chats?*', (route) => route.fulfill({ json: [chat] }))
  let requests = 0
  let release!: () => void
  const pending = new Promise<void>((resolve) => {
    release = resolve
  })
  await page.route('**/api/chats/one', async (route) => {
    requests++
    await pending
    await route.fulfill({ status: 204 })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'История и меню' }).click()
  const search = page.getByRole('searchbox', { name: 'Поиск по чатам' })
  await expect(search).not.toBeFocused()
  const border = () => search.evaluate((input) => getComputedStyle(input.parentElement!).borderColor)
  const initial = await border()
  await search.click()
  await expect(search).toBeFocused()
  expect(await border()).toBe(initial)

  const remove = page.getByRole('button', { name: 'Удалить чат «Смена ФИО»' })
  const dialog = page.getByRole('dialog', { name: 'Удалить чат?' })
  await remove.click()
  await dialog.getByText('Отмена').click()
  await expect(dialog).toBeHidden()
  expect(requests).toBe(0)
  await remove.click()
  try {
    await dialog.getByText('Удалить', { exact: true }).click()
    await expect(dialog).toBeHidden()
    await expect.poll(() => requests).toBe(1)
  } finally {
    release()
  }
  await expect(page.getByText('Здесь появятся ваши чаты')).toBeVisible()
  await expect(dialog).toHaveCount(0)
})
