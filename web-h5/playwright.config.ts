import { defineConfig } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import { dirname, resolve } from 'node:path'

const smokeDatabase = process.env.CAMPUS_DB_PATH
  ? resolve(process.env.CAMPUS_DB_PATH)
  : resolve(process.cwd(), '.playwright-data', `campus-playwright-${process.pid}.sqlite3`)
process.env.CAMPUS_DB_PATH = smokeDatabase
mkdirSync(dirname(smokeDatabase), { recursive: true })
const apiPort = process.env.CAMPUS_API_PORT ?? '8000'
const webPort = process.env.CAMPUS_WEB_PORT ?? '4178'
const pythonExecutable = JSON.stringify(process.env.CAMPUS_PYTHON_EXECUTABLE ?? 'python3')
const chromiumExecutablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
const utcHour = new Date().getUTCHours()
const localOffset = (12 - utcHour + 24) % 24
const timezoneOffset = localOffset > 14 ? localOffset - 24 : localOffset
const timezoneId = timezoneOffset === 0
  ? 'Etc/GMT'
  : `Etc/GMT${timezoneOffset < 0 ? '+' : '-'}${Math.abs(timezoneOffset)}`
process.env.TZ = timezoneId

export default defineConfig({
  testDir: './e2e',
  timeout: 90_000,
  fullyParallel: false,
  workers: 1,
  reporter: 'line',
  outputDir: './test-results',
  use: {
    baseURL: `http://127.0.0.1:${webPort}`,
    browserName: 'chromium',
    headless: true,
    timezoneId,
    acceptDownloads: true,
    ...(chromiumExecutablePath ? { launchOptions: { executablePath: chromiumExecutablePath } } : {}),
  },
  webServer: [
    {
      command: `${pythonExecutable} -m uvicorn server.main:app --host 127.0.0.1 --port ${apiPort}`,
      cwd: resolve(process.cwd(), '..'),
      url: `http://127.0.0.1:${apiPort}/api/health`,
      env: {
        CAMPUS_DB_PATH: smokeDatabase,
        CAMPUS_CORS_ORIGINS: `http://127.0.0.1:${webPort}`,
        TZ: timezoneId,
      },
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `npm run dev -- --host 127.0.0.1 --port ${webPort} --strictPort`,
      url: `http://127.0.0.1:${webPort}`,
      env: { VITE_API_BASE_URL: `http://127.0.0.1:${apiPort}` },
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
})
