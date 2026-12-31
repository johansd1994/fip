import type { Page } from '@playwright/test';
import { failure } from '../../src/test/payloads.ts';
import { cardPerformance, performance, upcomingCollection } from '../../src/test/upcoming.ts';
import { META } from '../api/league.ts';
import { cards as booking, prediction, upcoming } from '../api/upcoming.ts';
import { expect, noOverflow, override, test } from '../fixtures.ts';

const PATH = '/predictions/upcoming';
const cards = (page: Page) => page.getByRole('article');
const list = (items: typeof upcoming) => ({ ...upcomingCollection(items), ...META });

test('read the week, filter by competition, open a match and come back', async ({ page }) => {
  await page.goto('/dashboard');
  await page.getByRole('navigation').getByRole('link', { name: 'Predicciones' }).click();
  await expect(cards(page)).toHaveCount(4);
  const doubtful = cards(page).nth(1);
  await expect(doubtful).toContainText('Sin favorito claro');
  await expect(doubtful).toContainText('Los modelos no coinciden');
  await expect(cards(page).nth(2)).toContainText('Esta competición no tiene modelo');
  await expect(page.getByRole('region', { name: 'Cómo va' })).toContainText(
    'Todavía son pocos partidos para concluir',
  );

  await page.getByRole('combobox', { name: 'Competición' }).selectOption({ label: 'Liga Sintética' });
  await expect(page).toHaveURL(/\/predictions\?league=1$/);
  await expect(cards(page)).toHaveCount(3);

  await cards(page).first().getByRole('link').press('Enter');
  await expect(page).toHaveURL(/\/fixtures\/1$/);
  await page.getByRole('link', { name: 'Volver a las predicciones' }).click();
  await expect(page).toHaveURL(/\/predictions\?league=1$/);
});

test('the match page shows the upcoming prediction', async ({ page }) => {
  await override(page, '/fixtures/1/predictions', (route) =>
    route.fulfill({
      json: {
        fixture_id: 1,
        prediction: null,
        unavailable_reason: 'not_published',
        upcoming: prediction({ clear_favourite: false }),
        cards: booking(),
      },
    }),
  );
  await page.goto('/fixtures/1');
  const section = page.getByRole('region', { name: 'Predicción' });
  const outcomes = section.getByRole('list', { name: /^Probabilidades/ });
  await expect(outcomes.getByRole('listitem')).toHaveText([/51,2 %$/, /26,3 %$/, /22,5 %$/]);
  await expect(section).toContainText('Sin favorito claro');
  await expect(section).toContainText('Ganador: M1 · Elo');
  await expect(section.getByRole('heading', { name: 'Tarjetas' })).toBeVisible();
  await expect(section.getByRole('link', { name: 'Titular Inventado 1' })).toBeVisible();
  await page.setViewportSize({ width: 320, height: 800 });
  await noOverflow(page);
});

test('the likely starters of a match open with the keyboard', async ({ page }) => {
  await page.goto('/predictions');
  const first = cards(page).first();
  const player = first.getByRole('link', { name: 'Titular Inventado 1' });
  await expect(player).toBeHidden();
  await first.getByText('Titulares probables con más riesgo').press('Enter');
  await expect(player).toBeVisible();
  await page.setViewportSize({ width: 320, height: 800 });
  await noOverflow(page);
});

test('a match that starts while the page is open leaves the list', async ({ page }) => {
  await page.clock.install();
  await page.goto('/predictions');
  await expect(cards(page)).toHaveCount(4);
  await override(page, PATH, (route) => route.fulfill({ json: list(upcoming.slice(1)) }));
  await page.clock.runFor(61_000);
  await expect(cards(page)).toHaveCount(3);
});

test('an empty week and no measured match are said', async ({ page }) => {
  await override(page, PATH, (route) => route.fulfill({ json: list([]) }));
  await override(page, '/predictions/performance', (route) =>
    route.fulfill({ json: performance(0) }),
  );
  await override(page, '/predictions/cards/performance', (route) =>
    route.fulfill({ json: cardPerformance(0) }),
  );
  await page.goto('/predictions');
  await expect(page.getByText('No hay partidos programados en los próximos 7 días')).toBeVisible();
  await expect(page.getByText(/^Todavía no hay partidos medidos/)).toHaveCount(2);
  await expect(page.getByRole('table')).toHaveCount(0);
});

test('a failed list can be retried', async ({ page, guard }) => {
  guard.allow(/status of 503/);
  let down = true;
  await override(page, PATH, (route) => {
    if (!down) return route.continue();
    const reply = failure(503, 'database_unavailable', 'req-e2e-2');
    return route.fulfill({ status: reply.status, json: reply.body });
  });
  await page.goto('/predictions');
  const alert = page.getByRole('alert');
  await expect(alert).toContainText('req-e2e-2');
  down = false;
  await alert.getByRole('button', { name: 'Reintentar' }).click();
  await expect(cards(page)).toHaveCount(4);
});

for (const colorScheme of ['dark', 'light'] as const) {
  test.describe(`320 px, ${colorScheme}`, () => {
    test.use({ viewport: { width: 320, height: 800 }, colorScheme });
    test('the predictions fit without sideways scroll', async ({ page }) => {
      await page.goto('/predictions');
      await expect(cards(page)).toHaveCount(4);
      await expect(page.getByRole('table')).toHaveCount(2);
      for (const summary of await page.locator('summary').all()) await summary.click();
      await noOverflow(page);
    });
  });
}
