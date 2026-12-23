import { defineConfig } from '@playwright/test'

const chromiumExecutablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
const utcHour = new Date().getUTCHours()
const offset = (12 - utcHour + 24) % 24
const timezoneOffset = offset > 14 ? offset - 24 : offset
const timezoneId = timezoneOffset === 0
  ? 'Etc/GMT'
  : `Etc/GMT${timezoneOffset < 0 ? '+' : '-'}${Math.abs(timezoneOffset)}`

export default defineConfig({
  testDir: './e2e',
  testMatch: 'study-sessions.spec.ts',
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  reporter: 'line',
  outputDir: './test-results/study-sessions',
  use: {
    baseURL: process.env.STUDY_SESSIONS_WEB_URL ?? 'http://127.0.0.1:4179',
    browserName: 'chromium',
    headless: true,
    timezoneId,
    ...(chromiumExecutablePath ? { launchOptions: { executablePath: chromiumExecutablePath } } : {}),
  },
})
