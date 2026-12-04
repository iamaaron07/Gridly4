import { defineConfig } from '@playwright/test'

/**
 * End-to-end tests run against a running backend (seeded with demo data) and Vite dev server.
 *   backend:  cd backend && python -m app.seed --reset && uvicorn app.main:app --port 8000
 *   frontend: npm run dev
 * Set PW_CHROME_PATH to use an installed Chrome instead of Playwright's bundled browser.
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://127.0.0.1:5173',
    viewport: { width: 1440, height: 900 },
    screenshot: 'only-on-failure',
    launchOptions: process.env.PW_CHROME_PATH ? { executablePath: process.env.PW_CHROME_PATH } : {},
  },
})
