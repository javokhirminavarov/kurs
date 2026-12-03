import { defineConfig } from '@playwright/test';
import './require-services.mjs';
import { randomBytes } from 'node:crypto';
process.env.KURS_BROWSER_TEST_SECRET ||= randomBytes(32).toString('hex');
export default defineConfig({
  testDir: './e2e', testMatch: 'accounts.spec.ts', timeout: 30000, workers: 1,
  globalTeardown: './e2e/auth-teardown.ts',
  use: { baseURL: 'http://127.0.0.1:5177', browserName: 'chromium', channel: 'msedge', screenshot: 'only-on-failure', trace: 'off' },
  projects: [
    { name: 'mobile-360', use: { viewport: { width: 360, height: 800 }, isMobile: true, hasTouch: true } },
    { name: 'mobile-390', use: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } },
    { name: 'desktop-1440', use: { viewport: { width: 1440, height: 1000 } } },
  ],
  webServer: [
    { command: '..\\.venv\\Scripts\\python.exe ../tests/browser_server.py', url: 'http://127.0.0.1:8001/health', reuseExistingServer: false, timeout: 60000, env: { KURS_BROWSER_TEST_SECRET: process.env.KURS_BROWSER_TEST_SECRET } },
    { command: 'node e2e/auth-server.mjs', url: 'http://127.0.0.1:5177', reuseExistingServer: false },
  ], reporter: [['list']],
});
