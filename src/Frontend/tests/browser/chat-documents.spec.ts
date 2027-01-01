import { expect, test, type Page } from '@playwright/test'
import { mockStaffWorkspace } from './staff'
import type { Turn } from '../../src/chat/chatTypes'

async function openChat(page: Page, turn: Turn) {
  const chat = { id: 'one', title: 'Документы' }
  await page.route('**/api/chats?*', (route) => route.fulfill({ json: [chat] }))
  await page.route('**/api/chats/one/messages?*', (route) => route.fulfill({ json: [turn] }))
  await page.goto('/')
  await page.getByRole('button', { name: 'История и меню' }).click()
  await page.getByRole('button', { name: chat.title, exact: true }).click()
}

const titles = [
  'Заявление на материальную помощь',
  'Заявление об изменении гражданства',
  'Заявление об изменении ФИО',
  'Заявление о возврате денежных средств',
  'Заявление о назначении государственной социальной стипендии',
  'Справка о месте обучения для предоставления в Социальный фонд России',
]

for (const width of [360, 1280]) {
  test('каталог в чате помещается на экране шириной ' + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 760 })
    if (width === 360) await page.addInitScript(() => localStorage.setItem('volgaask.theme', 'dark'))
    const templates = titles.map((label, index) => ({ label, templateId: String(index) }))
    await mockStaffWorkspace(page)
    await page.route('**/api/chats/templates', (route) => route.fulfill({ json: templates }))
    await openChat(page, {
      id: 1, question: 'Какие документы можно оформить?', answer: 'Выберите документ для оформления.',
      showTemplateCatalog: true,
    })
    const catalog = page.getByRole('region', { name: 'Доступные шаблоны' })
    await expect(catalog.getByRole('button')).toHaveCount(titles.length)
    const list = catalog.locator('.catalog-results')
    expect(await list.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true)
    const last = catalog.getByRole('button').last()
    await last.scrollIntoViewIfNeeded()
    await expect(last).toBeInViewport({ ratio: 0.95 })
    const search = catalog.getByRole('searchbox')
    await search.fill('социальный фонд')
    await expect(catalog.getByRole('button')).toHaveCount(1)
    await expect(catalog.getByRole('status')).toHaveText('1 из 6')
    await search.fill('несуществующий')
    await expect(catalog.getByText('По вашему запросу ничего не найдено')).toBeVisible()
  })
}

for (const [label, mode] of [
  ['Продолжить оформление', 'keepDraft'],
  ['Отменить оформление', 'confirmCancellation'],
] as const) {
  test('подтверждение отмены отправляет явный выбор ' + mode, async ({ page }) => {
    await mockStaffWorkspace(page)
    await page.setViewportSize({ width: 360, height: 740 })
    await openChat(page, {
      id: 7, question: 'Отмени', answer: 'Вы действительно хотите прекратить оформление документа?',
      awaitingCancellation: true,
    })
    const actions = page.getByRole('group', { name: 'Подтверждение отмены' })
    await expect(actions.getByRole('button')).toHaveCount(2)
    const request = page.waitForRequest((req) => req.method() === 'POST' && req.url().endsWith('/messages'))
    await actions.getByRole('button', { name: label }).click()
    expect((await request).postDataJSON()).toEqual({ mode, question: label, expectedTurnId: 7 })
  })
}
