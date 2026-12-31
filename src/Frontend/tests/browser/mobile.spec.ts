import { expect, test } from '@playwright/test'
import { createDeferred } from '../support'
import { mockStaffWorkspace } from './staff'

test.use({ hasTouch: true, viewport: { width: 360, height: 740 }, reducedMotion: 'reduce' })

test('меню закрывается при смене темы и прокрутке', async ({ page }) => {
  await mockStaffWorkspace(page)
  await page.goto('/')
  await page.getByRole('button', { name: 'История и меню' }).tap()
  const settings = page.getByRole('button', { name: 'Настройки' })
  const menu = page.locator('.settings-popover')
  await settings.tap()
  await menu.getByRole('button').tap()
  await expect(menu).toBeHidden()
  await settings.tap()
  await expect(menu).toBeVisible()
  await page.locator('.history-drawer nav').dispatchEvent('scroll')
  await expect(menu).toBeHidden()
})

test('удержание чата открывает подтверждение, прокрутка отменяет удержание', async ({ page }) => {
  await mockStaffWorkspace(page)
  await page.route('**/api/chats?*', (route) => route.fulfill({ json: [{ id: 'one', title: 'Вопрос' }] }))
  await page.goto('/')
  await page.getByRole('button', { name: 'История и меню' }).tap()
  const drawer = page.getByRole('dialog', { name: 'История чатов' })
  const chat = drawer.getByRole('button', { name: 'Вопрос', exact: true })
  const dialog = page.getByRole('dialog', { name: 'Удалить чат?' })
  await expect(page.locator('.delete-chat')).toHaveCSS('opacity', '0')
  const touch = { pointerType: 'touch', isPrimary: true, clientY: 100 }
  await page.clock.install()
  await chat.dispatchEvent('pointerdown', touch)
  await chat.dispatchEvent('pointermove', { ...touch, clientY: 145 })
  await page.clock.fastForward(800)
  await expect(dialog).toHaveCount(0)
  await chat.dispatchEvent('pointerdown', touch)
  await page.clock.fastForward(800)
  await expect(dialog).toBeVisible()
  await chat.dispatchEvent('pointerup', touch)
  await chat.dispatchEvent('click', { detail: 1 })
  await dialog.getByText('Отмена').tap()
  await expect(chat).toBeVisible()
})

test('время проверки портала не сдвигает вкладки после загрузки', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 740 })
  await mockStaffWorkspace(page)
  const response = createDeferred<void>()
  let requests = 0
  await page.route('**/api/kb/browse?*', async (route) => {
    requests++
    await response.promise
    await route.fulfill({ json: {
      items: [], libraryCount: 0, portalCount: 0, sync: { refreshed: '2026-12-29T12:00:00Z' },
    } })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'История и меню' }).tap()
  await page.getByRole('button', { name: 'Управление документами' }).tap()
  await expect(page.locator('.catalog-time .skeleton')).toBeVisible()
  const tabs = page.getByRole('group', { name: 'Источник документов' })
  const top = () => tabs.evaluate((node) => node.getBoundingClientRect().top)
  const before = await top()
  response.resolve()
  await expect(page.getByText(/Портал проверен/)).toBeVisible()
  expect(await top()).toBe(before)

  await page.getByRole('button', { name: 'Шаблоны', exact: true }).tap()
  await page.getByRole('button', { name: 'База знаний', exact: true }).tap()
  await expect(page.getByText(/Портал проверен/)).toBeVisible()
  expect(await top()).toBe(before)
  expect(requests).toBe(1)
})
