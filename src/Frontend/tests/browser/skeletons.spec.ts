import { expect, test } from '@playwright/test'
import { mockStaffWorkspace } from './staff'

for (const mobile of [false, true]) {
  test('Загрузка профиля ' + (mobile ? 'на телефоне' : 'на компьютере'), async ({ page }) => {
    await page.setViewportSize(mobile ? { width: 375, height: 812 } : { width: 1366, height: 768 })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await page.addInitScript(
      (theme) => {
        sessionStorage.setItem('volgaask.management.staff.page', JSON.stringify('profile'))
        localStorage.setItem('volgaask.theme', theme)
      },
      mobile ? 'light' : 'dark'
    )
    await mockStaffWorkspace(page)
    await page.route('**/api/auth/me', (route) =>
      route.fulfill({ json: { id: 'staff', role: 'Employee', name: 'Анна', initials: 'АП' } })
    )
    let release!: () => void
    const gate = new Promise<void>((resolve) => {
      release = resolve
    })
    await page.route('**/api/auth/profile', async (route) => {
      await gate
      await route.fulfill({ json: { fullName: 'Примерова Анна Ивановна' } })
    })

    await page.goto('/')
    const status = page.getByRole('status', { name: 'Загрузка профиля' })
    try {
      await expect(page.getByRole('heading', { name: 'Мой профиль' })).toBeVisible()
      await expect(status).toBeVisible()
      const line = status.locator('.skeleton').first()
      await expect(line).toBeVisible()
      await expect(line).toHaveCSS('animation-name', 'none')
      expect(await status.evaluate((node) => node.scrollWidth <= node.clientWidth)).toBe(true)
    } finally {
      release()
    }
    await expect(page.getByRole('heading', { name: 'Примерова Анна Ивановна' })).toBeVisible()
    await expect(status).toHaveCount(0)
  })
}
