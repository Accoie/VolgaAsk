import type { Page } from '@playwright/test'

export async function mockStaffWorkspace(page: Page) {
  await page.route('**/api/**', (route) => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/auth/me')) return route.fulfill({ json: { id: 'staff', role: 'Employee', name: 'Анна' } })
    if (path.endsWith('/suggestions')) return route.fulfill({ json: { templates: [], documents: [] } })
    if (path.endsWith('/browse')) return route.fulfill({ json: { items: [], libraryCount: 0, portalCount: 0 } })
    return route.fulfill({ json: [] })
  })
}
