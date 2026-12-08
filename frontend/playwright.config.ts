import { defineConfig } from '@playwright/test'
import { fileURLToPath } from 'node:url'

const port = Number(process.env.SCAMSHIELD_E2E_PORT || 8011)
const baseURL = 'http://127.0.0.1:' + port
export default defineConfig({
  testDir: './tests',
  testMatch: '**/*.spec.ts',
  workers: 1,
  fullyParallel: false,
  retries: 0,
  reporter: 'list',
  use: {
    baseURL,
    browserName: 'chromium',
    viewport: { width: 1366, height: 900 },
    trace: 'off',
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH || undefined },
  },
  webServer: {
    command: 'python -m tests.serve_browser',
    cwd: fileURLToPath(new URL('../backend', import.meta.url)),
    url: baseURL + '/api/v1/health/ready',
    reuseExistingServer: false,
    timeout: 60_000,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 5000 },
    env: {
      SCAMSHIELD_DB_NAME: 'scamshield_test',
      SCAMSHIELD_ENV: 'test',
      SCAMSHIELD_HOSTS: '127.0.0.1,localhost',
      SCAMSHIELD_ORIGINS: baseURL,
      SCAMSHIELD_BACKEND_PORT: String(port),
    },
  },
})
