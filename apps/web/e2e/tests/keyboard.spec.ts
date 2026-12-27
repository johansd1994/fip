import type { Locator, Page } from '@playwright/test';
import { expect, test } from '../fixtures.ts';

/** The focused element shows a ring at least 2 px wide. */
const ring = (page: Page) =>
  page.evaluate(() => {
    const style = getComputedStyle(document.activeElement!);
    return style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) >= 2;
  });

/** Presses Tab until the target has the focus, with a visible ring on every stop. */
async function tabTo(page: Page, target: Locator) {
  await expect(target).toBeVisible();
  for (let stop = 0; stop < 60; stop += 1) {
    await page.keyboard.press('Tab');
    expect(await ring(page), await page.evaluate(() => document.activeElement!.outerHTML)).toBe(true);
    if (await target.evaluate((element) => element === document.activeElement)) return;
  }
  throw new Error('Tab never reached the target');
}

test('keyboard only: skip link, filters and a match', async ({ page }) => {
  await page.goto('/dashboard?league=1');
  await expect(page.getByRole('table', { name: 'Partidos' })).toBeVisible();
  await page.keyboard.press('Tab');
  const skip = page.getByRole('link', { name: 'Saltar al contenido' });
  await expect(skip).toBeFocused();
  await expect(skip).toBeInViewport();
  expect(await ring(page)).toBe(true);
  await page.keyboard.press('Enter');
  await expect(page.getByRole('main')).toBeFocused();

  const league = page.getByRole('combobox', { name: 'Competición' });
  await tabTo(page, league);
  await page.keyboard.press('ArrowDown');
  await expect(page).toHaveURL(/league=2/);
  await tabTo(page, page.getByRole('table', { name: 'Partidos' }).getByRole('link').first());
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/\/fixtures\/49$/);
  await expect(page.getByRole('main')).toBeFocused();
  await tabTo(page, page.getByRole('link', { name: 'Volver a los partidos' }));
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/dashboard\?league=2/);
});

test.describe('360 px', () => {
  test.use({ viewport: { width: 360, height: 800 } });
  test('keyboard only: the menu opens, leads somewhere and closes', async ({ page }) => {
    await page.goto('/dashboard');
    const menu = page.getByRole('button', { name: 'Menú' });
    const nav = page.getByRole('navigation', { name: 'Principal' });
    await expect(nav).toBeHidden();
    await tabTo(page, menu);
    await page.keyboard.press('Enter');
    await expect(menu).toHaveAttribute('aria-expanded', 'true');
    await page.keyboard.press('Escape');
    await expect(nav).toBeHidden();
    await page.keyboard.press('Enter');
    await tabTo(page, nav.getByRole('link', { name: 'Datos' }));
    await page.keyboard.press('Enter');
    await expect(page.getByRole('heading', { level: 1, name: 'Datos' })).toBeVisible();
    await expect(page.getByRole('main')).toBeFocused();
    await expect(nav).toBeHidden();
  });
});
