import { defineConfig } from '@playwright/test'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const port = 4176
const baseURL = `http://127.0.0.1:${port}`
export default defineConfig({
  testDir: './tests/browser',
  outputDir: join(tmpdir(), 'volgaask-browser-' + process.pid),
  use: { baseURL, channel: process.env.PLAYWRIGHT_CHANNEL },
  webServer: { command: `npm run dev -- --host 127.0.0.1 --port ${port} --strictPort`, url: baseURL },
})
