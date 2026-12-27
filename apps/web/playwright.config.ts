import { defineConfig } from '@playwright/test';
import { API_PORT, APP_PORT, HOST } from './e2e/ports.ts';

const app = `http://${HOST}:${APP_PORT}`;

export default defineConfig({
  testDir: 'e2e/tests',
  fullyParallel: true,
  forbidOnly: true,
  retries: 0, // a flaky test has to be seen
  reporter: 'list',
  timeout: 60_000,
  // Generous for a busy machine; assertions still finish as soon as they hold.
  expect: { timeout: 20_000 },
  // The installed Edge: no browser is downloaded.
  use: { baseURL: app, channel: 'msedge', trace: 'retain-on-failure', locale: 'es-CO' },
  webServer: [
    {
      command: 'node e2e/api/server.mjs',
      url: `http://${HOST}:${API_PORT}/api/v1/health`,
      reuseExistingServer: false,
    },
    {
      command: 'npx vite build && npx vite preview --config e2e/vite.config.ts',
      url: app,
      reuseExistingServer: false,
      timeout: 180_000,
    },
  ],
});
