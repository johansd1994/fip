import { failure, fixtures } from '../../src/test/payloads.ts';
import { leagues, matches, META } from '../api/league.ts';
import { expect, override, test } from '../fixtures.ts';

test('loading is announced until the answer arrives', async ({ page }) => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await override(page, '/fixtures', async (route) => {
    await held;
    await route.continue();
  });
  await page.goto('/dashboard');
  await expect(page.getByRole('status').filter({ hasText: 'Cargando partidos…' })).toBeVisible();
  release();
  await expect(page.getByRole('table', { name: 'Partidos' })).toBeVisible();
  await expect(page.getByText('Cargando partidos…')).toHaveCount(0);
});

test('an empty answer says there is nothing', async ({ page }) => {
  await override(page, '/fixtures', (route) => route.fulfill({ json: { ...fixtures([]), ...META } }));
  await page.goto('/dashboard');
  await expect(page.getByText('No hay partidos con estos filtros.')).toBeVisible();
  await expect(page.getByRole('table', { name: 'Partidos' })).toHaveCount(0);
  await page.goto('/players?q=nadie');
  await expect(page.getByText('Ningún jugador coincide con la búsqueda.')).toBeVisible();
});

test('a failure shows its request id and can be retried', async ({ page, guard }) => {
  guard.allow(/status of 503/);
  let down = true;
  await override(page, '/fixtures', (route) => {
    if (!down) return route.continue();
    const reply = failure(503, 'database_unavailable', 'req-e2e-1');
    return route.fulfill({ status: reply.status, json: reply.body });
  });
  await page.goto('/dashboard');
  const alert = page.getByRole('alert');
  await expect(alert).toContainText('database_unavailable');
  await expect(alert).toContainText('req-e2e-1');
  down = false;
  await alert.getByRole('button', { name: 'Reintentar' }).click();
  await expect(page.getByRole('table', { name: 'Partidos' })).toBeVisible();
  await expect(alert).toHaveCount(0);
});

test('data that is behind is said to be so', async ({ page }) => {
  const freshness = { status: 'stale' as const, observed_at: META.as_of };
  await override(page, '/fixtures', (route) =>
    route.fulfill({ json: { ...fixtures(matches.slice(0, 2)), ...META, freshness } }),
  );
  await page.goto('/dashboard');
  await expect(page.getByRole('status', { name: 'Datos desactualizados' })).toBeVisible();
});

test('an unknown match and an unknown address have their own page', async ({ page, guard }) => {
  guard.allow(/status of 404/);
  await page.goto('/fixtures/999');
  await expect(page.getByRole('heading', { level: 1, name: 'Partido no encontrado' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Reintentar' })).toHaveCount(0);
  await page.getByRole('link', { name: 'Volver a los partidos' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Inicio' })).toBeVisible();
  await page.goto('/nada');
  await expect(page.getByRole('heading', { level: 1, name: 'Página no encontrada' })).toBeVisible();
});

test('the season in progress is said to be so, with its last result', async ({ page }) => {
  await page.clock.setFixedTime(new Date('2026-12-01T12:00:00Z'));
  const [first] = leagues.items;
  const season = {
    ...first.seasons[0],
    season: '2026',
    fixtures: 1,
    last_result_at: '2026-11-08T01:30:00Z',
  };
  await override(page, '/leagues', (route) =>
    route.fulfill({ json: { ...leagues, items: [{ ...first, seasons: [season] }] } }),
  );
  await override(page, '/fixtures', (route) => route.fulfill({ json: { ...fixtures([]), ...META } }));
  await page.goto('/dashboard');
  await expect(page.getByRole('combobox', { name: 'Temporada' })).toContainText('2026/27 · En curso');
  await expect(page.getByRole('note', { name: 'Temporada en curso' })).toContainText(
    '07/11/2026, 20:30',
  );
});
