import { contrast, structure, targets, type Contrast } from '../audit.ts';
import { expect, noOverflow, test } from '../fixtures.ts';
import { SCREENS } from '../screens.ts';

for (const width of [360, 1440]) {
  test.describe(`${width} px`, () => {
    test.use({ viewport: { width, height: 900 } });
    for (const screen of SCREENS) {
      test(`${screen.name}: names, structure, scroll areas and target size`, async ({ page }) => {
        await page.goto(screen.path);
        await screen.ready(page);
        // The collapsed details hold content too.
        for (const summary of await page.locator('summary').all()) await summary.click();
        expect(await page.evaluate(structure)).toEqual([]);
        expect(await page.evaluate(targets)).toEqual([]);
      });
    }
  });
}

for (const colorScheme of ['dark', 'light'] as const) {
  test.describe(colorScheme, () => {
    test.use({ colorScheme });
    test('text and control borders meet the contrast minimum on every screen', async ({ page }) => {
      test.slow();
      const least: Record<string, number> = {};
      const low: string[] = [];
      for (const screen of SCREENS) {
        await page.goto(screen.path);
        await screen.ready(page);
        const found = await page.evaluate(contrast);
        for (const [kind, items] of Object.entries(found) as [string, Contrast[]][]) {
          for (const item of items) {
            least[kind] = Math.min(least[kind] ?? 21, item.ratio);
            if (item.ratio < item.needed) low.push(`${screen.name} ${kind} ${item.ratio}: ${item.what}`);
          }
        }
      }
      console.log(`lowest contrast, ${colorScheme}: text ${least.text}:1, control borders ${least.borders}:1`);
      expect([...new Set(low)]).toEqual([]);
    });
  });
}

test.describe('reduced motion', () => {
  test.use({ contextOptions: { reducedMotion: 'reduce' } });
  test('nothing moves, the chart included', async ({ page }) => {
    await page.clock.install();
    await page.goto('/teams?team=10&vs=11');
    const chart = page.getByRole('img').locator('svg');
    await expect(chart).toBeVisible();
    const drawn = await chart.innerHTML();
    await page.clock.runFor(2_000);
    expect(await chart.innerHTML()).toBe(drawn);
    expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
  });
});

// 1440 px zoomed to 200 % leaves 720 CSS px.
test.describe('200 % zoom', () => {
  test.use({ viewport: { width: 720, height: 450 }, deviceScaleFactor: 2 });
  test('every screen still fits and keeps its title', async ({ page }) => {
    test.slow();
    for (const screen of SCREENS) {
      await page.goto(screen.path);
      await screen.ready(page);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      await noOverflow(page);
    }
  });
});
