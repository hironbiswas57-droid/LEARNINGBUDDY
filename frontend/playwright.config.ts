import { defineConfig } from '@playwright/test';
import { existsSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const PORT = Number(process.env.E2E_PORT || 8131);
const media = ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'];
// Use Chrome when it is installed, so nobody has to download another browser.
const chrome = !process.env.CI && existsSync('/Applications/Google Chrome.app');

/** Runs the real server with an empty database and a stand-in for the AI provider. Build the frontend first. */
export default defineConfig({
  testDir: 'e2e',
  fullyParallel: true,
  workers: 4,
  timeout: 40_000,
  expect: { timeout: 8_000 },
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['github'], ['list']] : 'list',
  use: { baseURL: `http://127.0.0.1:${PORT}`, viewport: { width: 1280, height: 860 }, trace: 'retain-on-failure', ...(chrome ? { channel: 'chrome' } : {}), launchOptions: { args: media } },
  webServer: {
    command: `${process.env.PYTHON || 'python3'} -m learnmate`, cwd: '..', url: `http://127.0.0.1:${PORT}/api/v1/health/ready`, reuseExistingServer: false,
    env: { PORT: String(PORT), LEARNMATE_ENV: 'development', LLM_PROVIDER: 'mock', REQUEST_RATE_PER_MINUTE: '5000', DATABASE_PATH: join(mkdtempSync(join(tmpdir(), 'learnmate-e2e-')), 'learnmate.db'), LEARNMATE_BOOTSTRAP_ADMIN_EMAIL: 'root@example.test', LEARNMATE_BOOTSTRAP_ADMIN_PASSWORD: 'long enough password' },
  },
});
