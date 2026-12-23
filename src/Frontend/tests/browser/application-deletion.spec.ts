import { expect, test } from '@playwright/test'
import { mockStaffWorkspace } from './staff'

test('удаление заявления и очистка истории сразу закрывают подтверждение', async ({ page }) => {
  await mockStaffWorkspace(page)
  let rows = ['Первое', 'Второе'].map((title, index) => ({
    id: String(index + 1),
    title,
    applicant: 'Тест',
    createdAt: '2026-01-01T10:00:00Z',
  }))
  const deleted: string[] = []
  await page.route('**/api/applications**', async (route) => {
    const request = route.request()
    if (request.method() === 'GET') return route.fulfill({ json: rows })
    const path = new URL(request.url()).pathname
    deleted.push(path)
    rows = path === '/api/applications' ? [] : rows.filter((row) => !path.endsWith('/' + row.id))
    await route.fulfill({ status: 204 })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'История и меню' }).click()
  await page.getByRole('button', { name: 'Обработка заявлений' }).click()
  const remove = page.getByRole('button', { name: 'Удалить заявление «Первое»' })
  const dialog = page.getByRole('dialog')
  await remove.click()
  await dialog.getByText('Отмена').click()
  await expect(dialog).toBeHidden()
  expect(deleted).toEqual([])

  await remove.click()
  await dialog.getByText('Подтвердить удаление').click()
  await expect(dialog).toBeHidden()
  await expect(remove).toHaveCount(0)
  await expect(page.getByText('Второе', { exact: true })).toBeVisible()

  const clear = page.getByRole('button', { name: 'Очистить историю', exact: true })
  await clear.click()
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  expect(deleted).toEqual(['/api/applications/1'])
  await clear.click()
  await dialog.getByText('Подтвердить очистку').click()
  await expect(dialog).toBeHidden()
  await expect(page.getByText('У вас пока нет заявлений.')).toBeVisible()
  expect(deleted).toEqual(['/api/applications/1', '/api/applications'])
})
