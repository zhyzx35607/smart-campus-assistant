import { defineConfig } from '@playwright/test'
import { resolve } from 'node:path'

const smokeDatabase = process.env.CAMPUS_DB_PATH
  ? resolve(process.env.CAMPUS_DB_PATH)
  : resolve(process.cwd(), 'test-results', `campus-playwright-${process.pid}.sqlite3`)
const apiPort = process.env.CAMPUS_API_PORT ?? '8000'
const webPort = process.env.CAMPUS_WEB_PORT ?? '4178'

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  reporter: 'line',
  outputDir: './test-results',
  use: {
    baseURL: `http://127.0.0.1:${webPort}`,
    browserName: 'chromium',
    headless: true,
    acceptDownloads: true,
  },
  webServer: [
    {
      command: `python3 -m uvicorn server.main:app --host 127.0.0.1 --port ${apiPort}`,
      cwd: resolve(process.cwd(), '..'),
      url: `http://127.0.0.1:${apiPort}/api/health`,
      env: {
        CAMPUS_DB_PATH: smokeDatabase,
        CAMPUS_CORS_ORIGINS: `http://127.0.0.1:${webPort}`,
      },
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `npm run dev -- --host 127.0.0.1 --port ${webPort} --strictPort`,
      url: `http://127.0.0.1:${webPort}`,
      env: { VITE_API_BASE_URL: `http://127.0.0.1:${apiPort}` },
      reuseExistingServer: false,
      timeout: 30_000,
    },
  ],
})
