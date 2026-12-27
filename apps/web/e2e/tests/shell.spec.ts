import { expect, noOverflow, test } from '../fixtures.ts';
import { SCREENS } from '../screens.ts';

test('the sidebar collapses, keeps its link names and stays collapsed', async ({ page }) => {
  await page.goto('/dashboard');
  const sidebar = page.locator('.sidebar');
  const width = () => sidebar.evaluate((element) => element.getBoundingClientRect().width);
  await expect.poll(width).toBe(240);
  const toggle = page.getByRole('button', { name: 'Contraer menú lateral' });
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-pressed', 'true');
  await expect.poll(width).toBe(64);
  await page.reload();
  await expect.poll(width).toBe(64);
  await page.getByRole('link', { name: 'Modelos' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Modelos' })).toBeVisible();
});

test('the theme follows the system, and a choice survives a reload', async ({ page }) => {
  const html = page.locator('html');
  const canvas = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.goto('/dashboard');
  await expect(html).toHaveAttribute('data-theme', 'dark');
  await expect.poll(canvas).toBe('rgb(16, 26, 37)');
  await page.getByRole('button', { name: 'Usar tema claro' }).click();
  await expect.poll(canvas).toBe('rgb(243, 246, 245)');
  await page.reload();
  await expect(html).toHaveAttribute('data-theme', 'light');
  await expect(page.getByRole('button', { name: 'Usar tema oscuro' })).toBeVisible();
});

test('the icon is a local file', async ({ page }) => {
  await page.goto('/dashboard');
  const href = await page.locator('link[rel="icon"]').getAttribute('href');
  expect(href).toBe('/favicon.svg');
  const found = await page.request.get(href!);
  expect(found.headers()['content-type']).toContain('image/svg+xml');
});

for (const width of [360, 768, 1440]) {
  for (const colorScheme of ['dark', 'light'] as const) {
    test.describe(`${width} px, ${colorScheme}`, () => {
      test.use({ viewport: { width, height: 900 }, colorScheme });
      test('no screen scrolls sideways', async ({ page }) => {
        test.slow();
        for (const screen of SCREENS) {
          await page.goto(screen.path);
          await screen.ready(page);
          await noOverflow(page);
        }
      });
    });
  }
}
