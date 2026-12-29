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

test('вкладки документов занимают всю высоту переключателя и не переносятся', async ({ page }) => {
  await mockStaffWorkspace(page)
  await page.goto('/')
  await openSection(page, 'Управление документами')
  const tabs = page.getByRole('group', { name: 'Раздел документов' })
  for (const width of [1280, 320]) {
    await page.setViewportSize({ width, height: 800 })
    for (const name of ['База знаний', 'Шаблоны']) {
      const tab = tabs.getByRole('button', { name })
      await tab.hover({ position: { x: 8, y: 2 } })
      await expect(tab).toHaveCSS('white-space', 'nowrap')
      expect(
        await tab.evaluate((button) => {
          const group = button.parentElement!
          const style = getComputedStyle(group)
          const height = group.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom)
          return button.clientHeight === height && group.scrollWidth <= group.clientWidth && button.matches(':hover')
        })
      ).toBe(true)
    }
  }
})
