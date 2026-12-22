import { mockStaffWorkspace } from './staff'
import { expect, test, type Page } from '@playwright/test'

async function openSection(page: Page, name: string) {
  await page.getByRole('button', { name: 'История и меню' }).click()
  await page.getByRole('button', { name, exact: true }).click()
}

async function measureUploadTabs(page: Page) {
  await openSection(page, 'Обработка заявлений')
  await page.getByRole('button', { name: 'Новое заявление' }).click()
  const file = page.getByRole('button', { name: 'Файл или фото' })
  const text = page.getByRole('button', { name: 'Вставить текст' })
  await text.click()
  await expect(text).toHaveAttribute('aria-pressed', 'true')
  await expect(file).toBeVisible()
  return Promise.all(
    [file, text].map((tab) =>
      tab.evaluate((element) => {
        const { width, height, top } = element.getBoundingClientRect()
        return { width, height, top, overflow: element.scrollWidth > element.clientWidth }
      })
    )
  )
}

test('на узком экране кнопки загрузки заявления не зависят от порядка открытия разделов', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 })
  await mockStaffWorkspace(page)
  await page.goto('/')
  const before = await measureUploadTabs(page)
  expect(before[0]).toEqual(before[1])
  expect(before[0]?.height).toBeGreaterThanOrEqual(44)
  expect(before[0]?.overflow).toBe(false)
  await openSection(page, 'Управление документами')
  await expect(page.getByRole('button', { name: 'Шаблоны', exact: true })).toBeVisible()
  expect(await measureUploadTabs(page)).toEqual(before)
})
