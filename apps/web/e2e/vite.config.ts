import { defineConfig } from 'vite';
import { API_PORT, APP_PORT, HOST } from './ports.ts';

// Serves the built app. Its only API is the synthetic one, never the local backend.
export default defineConfig({
  preview: {
    host: HOST,
    port: APP_PORT,
    strictPort: true,
    proxy: { '/api': `http://${HOST}:${API_PORT}` },
  },
});
