import type { Page, WebSocketRoute } from '@playwright/test';
import { failure } from '../../src/test/payloads.ts';
import { liveMatch, liveSeen, worker } from '../../src/test/live.ts';
import { liveBoard, liveMatches } from '../api/live.ts';
import { expect, noOverflow, override, test } from '../fixtures.ts';

const region = (page: Page, name: string | RegExp) => page.getByRole('region', { name });
const announced = (page: Page) => page.locator('[aria-live="polite"]');
const first = (page: Page) => page.getByRole('article').first();

/** The server side of the channel, held by the test. */
async function channel(page: Page) {
  const sockets: WebSocketRoute[] = [];
  await page.routeWebSocket(/\/api\/v1\/ws\/live/, (socket) => {
    sockets.push(socket);
  });
  return sockets;
}

test('a change is read and said, and a lost channel comes back', async ({ page }) => {
  const sockets = await channel(page);
  let goals = 1;
  await override(page, '/live', (route) => {
    const live = liveSeen({ score: { home: goals, away: 0 } });
    const items = [liveMatch(1, { ...liveMatches[0], live }), ...liveMatches.slice(1)];
    return route.fulfill({ json: { ...liveBoard(), items } });
  });
  await page.goto('/live');
  const status = region(page, 'Estado del seguimiento');
  await expect(status).toContainText('Conectado');
  expect(sockets[0].url()).toMatch(/\/api\/v1\/ws\/live\?last_sequence=7$/);

  goals = 2;
  sockets[0].send(
    JSON.stringify({ type: 'changed', sequence: 8, fixture_id: 1, change_type: 'state' }),
  );
  await expect(first(page).getByRole('list', { name: 'Marcador' })).toContainText('2');
  await expect(announced(page)).toContainText('Marcador: Atlético Inventado 2');

  await sockets[0].close();
  await expect(announced(page)).toHaveText('Se perdió la conexión en vivo.');
  await expect.poll(() => sockets.length).toBe(2);
  await expect(status).toContainText('Conectado');
  expect(sockets[1].url()).toMatch(/last_sequence=(7|8)$/);
});

test('a chosen match is in the address: keyboard, reload and Back', async ({ page }) => {
  await page.goto('/dashboard');
  await page.getByRole('navigation').getByRole('link', { name: 'En vivo' }).click();
  await expect(page.getByRole('note', { name: 'Datos sintéticos' })).toBeVisible();
  await first(page).getByRole('link').press('Enter');
  await expect(page).toHaveURL(/\/live\?match=1$/);
  const heading = page.getByRole('heading', { name: /^Partido elegido/ });
  await expect(heading).toBeFocused();
  const chosen = region(page, /^Partido elegido/);
  await expect(chosen.getByRole('img').locator('svg')).toBeVisible();
  await expect(chosen.getByRole('table', { name: /^Cada cambio/ }).getByRole('row')).toHaveCount(5);
  await page.reload();
  await expect(heading).toBeVisible();
  await expect(heading).not.toBeFocused();
  await page.goBack();
  await expect(page).toHaveURL(/\/live$/);
  await expect(heading).toHaveCount(0);
});

const states: [string, Parameters<typeof liveBoard>[0], string][] = [
  ['no matches', { items: [] }, 'No hay partidos hoy'],
  ['worker off', { worker: null }, 'Apagado: nunca se ha ejecutado'],
  ['no quota', { worker: worker({ state: 'no_quota' }) }, 'Sin cuota'],
];
for (const [name, extra, message] of states) {
  test(`state: ${name}`, async ({ page }) => {
    await override(page, '/live', (route) => route.fulfill({ json: liveBoard(extra) }));
    await page.goto('/live');
    await expect(page.getByRole('main')).toContainText(message);
  });
}

test('stale, corrected, without sendings-off data and not covered are written', async ({ page }) => {
  await page.goto('/live');
  await expect(first(page)).toContainText('Marcador corregido');
  await expect(first(page)).toContainText('Atrasado');
  const cup = page.getByRole('article').filter({ hasText: 'Copa Sintética' });
  await expect(cup).toContainText('las copas no tienen modelo');
  await expect(cup).toContainText('Expulsados: sin dato');
});

test('without the API it says so and offers to retry', async ({ page, guard }) => {
  guard.allow(/status of 503/);
  let down = true;
  await override(page, '/live', (route) => {
    if (!down) return route.continue();
    const reply = failure(503, 'database_unavailable');
    return route.fulfill({ status: reply.status, json: reply.body });
  });
  await page.goto('/live');
  const alert = page.getByRole('alert');
  await expect(alert).toContainText('database_unavailable');
  down = false;
  await alert.getByRole('button', { name: 'Reintentar' }).click();
  await expect(first(page)).toBeVisible();
});

for (const width of [375, 1366]) {
  test.describe(`${width} px`, () => {
    test.use({ viewport: { width, height: 800 } });
    test('the board and a chosen match do not scroll sideways', async ({ page }) => {
      await page.goto('/live?match=1');
      await expect(page.getByRole('img').locator('svg')).toBeVisible();
      await noOverflow(page);
    });
  });
}
