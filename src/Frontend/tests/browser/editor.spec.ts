import { mockStaffWorkspace } from './staff'
import { expect, test, type Page } from '@playwright/test'
import JSZip from 'jszip'
import { createDeferred } from '../support'

const documentTitle = 'Справка'
const paragraph = 'Окончание обучения: ____ г.'
const template = { id: 'form', title: documentTitle, revision: 1, filename: 'form.docx' }
const field = { key: 'graduation', type: 'date', label: 'Дата окончания', required: true }

async function makeDocument(text: string) {
  const zip = new JSZip()
  zip.file(
    '[Content_Types].xml',
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
  )
  zip.file(
    '_rels/.rels',
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="main" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
  )
  zip.file(
    'word/document.xml',
    `<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
 <w:body><w:p><w:bookmarkStart w:id="1" w:name="va_edit_para_0"/><w:r><w:t>${text}</w:t></w:r>
 <w:bookmarkEnd w:id="1"/></w:p><w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body></w:document>`
  )
  return zip.generateAsync({ type: 'nodebuffer' })
}

async function openLibrary(page: Page) {
  await mockStaffWorkspace(page)
  await page.route('**/api/templates**', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (path === '/api/templates') return route.fulfill({ json: [template] })
    if (path.endsWith('/editor'))
      return route.fulfill({
        json: {
          ...template,
          blocks: [{ text: paragraph }],
          components: [field],
          library_components: [field],
          profile_sources: [],
        },
      })
    if (path.endsWith('/layout') || path.endsWith('/preview')) {
      const { edits } = route.request().postDataJSON()
      const text = edits.length ? paragraph.replace('____', '{{ graduation }}') : paragraph
      return route.fulfill({ body: await makeDocument(text) })
    }
    return route.fulfill({ json: [] })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'История и меню' }).click()
  await page.getByRole('button', { name: 'Управление документами' }).click()
  await page.getByRole('button', { name: 'Шаблоны', exact: true }).click()
}

async function openEditor(page: Page) {
  await openLibrary(page)
  await page.getByRole('button', { name: 'Редактировать', exact: true }).click()
}

test('на телефоне весь лист виден по ширине, при увеличении доступен левый край', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  await openLibrary(page)
  await page.getByRole('button', { name: 'Предпросмотр', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: documentTitle })
  const sheet = dialog.frameLocator('iframe').locator('section.docx')
  await expect(sheet).toBeVisible()
  const fits = () => sheet.evaluate((node) => {
    const root = node.ownerDocument.documentElement
    return root.scrollWidth <= root.clientWidth + 1 && node.getBoundingClientRect().left >= -1
  })
  await expect.poll(fits).toBe(true)
  await dialog.getByRole('button', { name: '100%' }).click()
  await expect.poll(fits).toBe(false)
  expect(await sheet.evaluate((node) => node.getBoundingClientRect().left)).toBeGreaterThanOrEqual(0)
  await dialog.getByRole('button', { name: 'По ширине' }).click()
  await expect.poll(fits).toBe(true)
})

test('сотрудник заменяет пропуск в DOCX полем и публикует только выбранную правку', async ({ page }) => {
  await openEditor(page)
  const finish = createDeferred<void>()
  await page.route('**/api/templates/form/publish', async (route) => {
    await finish.promise
    await route.fulfill({ json: { revision: 2 } })
  })
  const document = page.frameLocator('iframe[title="Макет шаблона DOCX"]')
  const row = document.getByText(paragraph, { exact: true })
  await row.click()
  await page.keyboard.press('Control+Home')
  const start = paragraph.indexOf('____')
  for (let index = 0; index < start; index++) await page.keyboard.press('ArrowRight')
  for (let index = 0; index < 4; index++) await page.keyboard.press('Shift+ArrowRight')
  expect(await row.evaluate((node) => node.ownerDocument.getSelection()?.toString())).toBe('____')
  await page.getByRole('button', { name: /Дата окончания Обязательное/ }).click()
  await expect(document.getByText(field.label, { exact: true })).toBeVisible()
  const publication = page.waitForRequest('**/api/templates/form/publish')
  await page.getByRole('button', { name: 'Опубликовать' }).click()
  const request = await publication
  try {
    expect(request.postDataJSON().edits).toEqual([
      { paragraph: 0, start, end: start + 4, text: '', component: field.key },
    ])
    await expect(page.getByLabel('Название шаблона')).toBeDisabled()
    await expect(page.getByRole('button', { name: 'Отменить правку' })).toBeDisabled()
  } finally {
    finish.resolve()
  }
  await expect(page.getByRole('heading', { name: 'Управление документами' })).toBeVisible()
})

test('перенос и вставка в середине абзаца сохраняют текст без разметки', async ({ page }) => {
  await openEditor(page)
  const frame = page.frameLocator('iframe[title="Макет шаблона DOCX"]')
  const row = frame.locator('p[data-paragraph="0"]')
  await row.click()
  await page.keyboard.press('Control+Home')
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('Enter')
  await row.evaluate((node) => {
    const data = new DataTransfer()
    data.setData('text/plain', 'Первая\r\nВторая')
    data.setData('text/html', '<b>Лишняя разметка</b>')
    node.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }))
  })
  await expect(row).toContainText('Втораякончание')
  const publication = page.waitForRequest('**/api/templates/form/publish')
  await page.getByRole('button', { name: 'Опубликовать' }).click()
  expect((await publication).postDataJSON().edits).toEqual([
    { paragraph: 0, start: 1, end: 1, text: '\n' },
    { paragraph: 0, start: 2, end: 2, text: 'Первая\nВторая' },
  ])
})

test('в мобильном редакторе действия компонента выровнены и помещаются в строку', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 })
  await openEditor(page)
  const row = page.locator('.component-row').filter({ hasText: field.label })
  await expect(row).toBeVisible()
  const sizes = await row.getByRole('button').evaluateAll((buttons) =>
    buttons.map((button) => {
      const { width, height } = button.getBoundingClientRect()
      return { width, height }
    })
  )
  expect(sizes).toHaveLength(3)
  expect(new Set(sizes.map(({ height }) => height)).size).toBe(1)
  expect(sizes.every(({ width }) => width >= 44)).toBe(true)
  expect(await row.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true)
})
