import { defineConfig, devices } from '@playwright/test';
export default defineConfig({
  testDir: './e2e-map', timeout: 30000,
  use: { baseURL: 'http://127.0.0.1:5180', trace: 'retain-on-failure', screenshot: 'on' },
  projects: [{ name: 'mobile', use: { ...devices['Pixel 7'] } }, { name: 'desktop', use: { viewport: { width: 1440, height: 1000 } } }],
  webServer: { command: 'node require-services.mjs && python -m http.server 5180 --bind 127.0.0.1 --directory dist-connected', url: 'http://127.0.0.1:5180', reuseExistingServer: false },
});
