import { defineConfig } from '@playwright/test'
import { resolve } from 'node:path'

const smokeDatabase = resolve(process.cwd(), 'test-results', `campus-playwright-${process.pid}.sqlite3`)

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  reporter: 'line',
  outputDir: './test-results',
  use: {
    baseURL: 'http://127.0.0.1:4178',
    browserName: 'chromium',
    headless: true,
    acceptDownloads: true,
  },
  webServer: [
    {
      command: 'python3 -m uvicorn server.main:app --host 127.0.0.1 --port 8000',
      cwd: resolve(process.cwd(), '..'),
      url: 'http://127.0.0.1:8000/api/health',
      env: {
        CAMPUS_DB_PATH: smokeDatabase,
        CAMPUS_CORS_ORIGINS: 'http://127.0.0.1:4178',
      },
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --port 4178 --strictPort',
      url: 'http://127.0.0.1:4178',
      env: { VITE_API_BASE_URL: 'http://127.0.0.1:8000' },
      reuseExistingServer: false,
      timeout: 30_000,
    },
  ],
})
