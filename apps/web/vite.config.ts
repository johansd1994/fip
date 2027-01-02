/// <reference types="vitest/config" />
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // changeOrigin as the string form did: only the Host changes. The WebSocket keeps the
    // Origin of the page, which the API checks against its list.
    proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true, ws: true } },
  },
  test: {
    environment: 'jsdom',
    // e2e/ belongs to Playwright.
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: ['./src/test/setup.ts'],
    // Room for the longer waits of src/test/setup.ts on a busy machine.
    testTimeout: 40_000,
  },
});
