import { defineConfig } from '@playwright/test';
import base from './playwright.config.ts';

// `npm run captures`: rewrites the public screenshots. Not part of the ordinary test run.
export default defineConfig({ ...base, testDir: 'e2e/captures', workers: 1 });
