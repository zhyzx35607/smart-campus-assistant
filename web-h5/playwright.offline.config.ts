import { defineConfig } from '@playwright/test'

const webPort = process.env.CAMPUS_OFFLINE_WEB_PORT ?? '4179'

export default defineConfig({
  testDir: './e2e',
  testMatch: 'exam-itinerary-offline.spec.ts',
  fullyParallel: false,
  workers: 1,
  reporter: 'line',
  outputDir: './test-results-offline',
  use: {
    baseURL: `http://127.0.0.1:${webPort}`,
    browserName: 'chromium',
    headless: true,
    acceptDownloads: true,
  },
  webServer: {
    command: `npm run dev -- --host 127.0.0.1 --port ${webPort} --strictPort`,
    url: `http://127.0.0.1:${webPort}`,
    env: { VITE_API_BASE_URL: '' },
    reuseExistingServer: false,
    timeout: 60_000,
  },
})
