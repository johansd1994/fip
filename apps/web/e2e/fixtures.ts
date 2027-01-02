// Every test fails on a console error, an uncaught error or a request that leaves the app.
import { expect, test as base, type Page } from '@playwright/test';
import { APP_PORT, HOST } from './ports.ts';

type Guard = { /** An error the test provokes on purpose. */ allow: (expected: RegExp) => void };

export const test = base.extend<{ guard: Guard }>({
  guard: [
    async ({ context }, use) => {
      // The live channel opens and stays silent: a test that drives it routes it itself.
      await context.routeWebSocket(/\/api\/v1\/ws\/live/, () => {});
      const problems: string[] = [];
      const allowed: RegExp[] = [];
      const origin = `http://${HOST}:${APP_PORT}`;
      await context.route(
        (url) => url.origin !== origin,
        (route) => {
          problems.push(`external request: ${route.request().url()}`);
          return route.abort();
        },
      );
      context.on('console', (message) => {
        if (message.type() === 'error') problems.push(message.text());
      });
      context.on('weberror', (error) => problems.push(String(error.error())));
      await use({ allow: (expected) => allowed.push(expected) });
      expect(problems.filter((found) => !allowed.some((expected) => expected.test(found)))).toEqual([]);
    },
    { auto: true },
  ],
});

export { expect };

/** Answers one path of the API from the test instead of the synthetic server. */
export const override = (page: Page, path: string, handler: Parameters<Page['route']>[1]) =>
  page.route((url) => url.pathname === `/api/v1${path}`, handler);

export const noOverflow = async (page: Page) =>
  expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth))
    .toBeLessThanOrEqual(0);
