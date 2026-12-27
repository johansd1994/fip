import type { Page } from '@playwright/test';
import { failure } from '../../src/test/payloads.ts';
import { matches } from '../api/league.ts';
import { expect, override, test } from '../fixtures.ts';

const select = (page: Page, name: string) => page.getByRole('combobox', { name, exact: true });
const table = (page: Page, name: string | RegExp) => page.getByRole('table', { name });
const rows = (page: Page, name: string | RegExp) => table(page, name).getByRole('row');

test('filter the dashboard, page, open a match and come back to the same view', async ({ page }) => {
  await page.goto('/');
  await expect(page).toHaveURL(/\/dashboard$/);
  await select(page, 'Competición').selectOption({ label: 'Liga Sintética' });
  await expect(page.getByRole('group', { name: 'Partidos', exact: true })).toContainText('48');

  await page.getByLabel('Desde').fill('2024-08-01');
  await page.getByLabel('Hasta').fill('2024-09-30');
  await page.getByRole('button', { name: 'Aplicar fechas' }).click();
  await expect(page).toHaveURL(/\?league=1&from=2024-08-01&to=2024-09-30$/);
  await expect(page.getByRole('group', { name: 'Partidos', exact: true })).toContainText('31');
  await expect(rows(page, 'Partidos')).toHaveCount(26);
  await page.getByRole('button', { name: 'Cargar más partidos' }).click();
  await expect(rows(page, 'Partidos')).toHaveCount(32);
  await expect(page.getByRole('button', { name: 'Cargar más partidos' })).toHaveCount(0);

  const list = page.url();
  const [first] = matches;
  await rows(page, 'Partidos').nth(1).getByRole('link').click();
  await expect(page).toHaveURL(/\/fixtures\/1$/);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(
    new RegExp(`${first.home.name}.*${first.away.name}`),
  );
  const { home, away } = first.score!;
  await expect(page.getByRole('region', { name: 'Resultado' })).toContainText(`${home} – ${away}`);
  const prediction = page.getByRole('region', { name: 'Predicción' });
  await expect(prediction.getByRole('listitem')).toHaveText([
    `Gana ${first.home.name}25,1 %`,
    'Empate20,0 %',
    `Gana ${first.away.name}54,9 %`,
  ]);
  await expect(prediction).toContainText(
    `Resultado real a los 90 minutos: ${first.home.name} ${home} – ${away} ${first.away.name}`,
  );
  await expect(prediction).toContainText('Evaluación retrospectiva');

  const kept = async () => {
    await expect(page).toHaveURL(list);
    await expect(select(page, 'Competición')).toHaveValue('1');
    await expect(page.getByLabel('Desde')).toHaveValue('2024-08-01');
    await expect(page.getByLabel('Hasta')).toHaveValue('2024-09-30');
    await expect(table(page, 'Partidos')).toBeVisible();
  };
  await page.getByRole('link', { name: 'Volver a los partidos' }).click();
  await kept();
  await rows(page, 'Partidos').nth(1).getByRole('link').click();
  await expect(page).toHaveURL(/\/fixtures\/1$/);
  await page.goBack();
  await kept();
});

test('a view can be reloaded and shared by its address', async ({ page, context }) => {
  await page.goto('/dashboard?league=2&season=2024');
  const same = async (shown: Page) => {
    await expect(select(shown, 'Competición')).toHaveValue('2');
    await expect(select(shown, 'Temporada')).toHaveValue('2024');
    await expect(rows(shown, 'Partidos')).toHaveCount(9);
  };
  await same(page);
  await page.reload();
  await same(page);
  const other = await context.newPage();
  await other.goto(page.url());
  await same(other);

  await page.goto('/models?split=test&metric=brier');
  await page.reload();
  await expect(select(page, 'Evaluación')).toHaveValue('test');
  await expect(table(page, 'Comparación: Brier, Test (2024/25), Todas las ligas')).toBeVisible();
});

test('a team is looked at and compared with another', async ({ page }) => {
  await page.goto('/dashboard');
  await page.getByRole('navigation').getByRole('link', { name: 'Equipos' }).click();
  await select(page, 'Equipo').selectOption({ label: 'Atlético Inventado' });
  const played = matches.filter((match) => [match.home.id, match.away.id].includes(10)).length;
  await expect(rows(page, 'Indicadores de Atlético Inventado').nth(1)).toContainText(`Partidos${played}`);
  await select(page, 'Comparar con (opcional)').selectOption({ label: 'Deportivo Ficticio' });
  await expect(page).toHaveURL(/team=10&vs=11/);
  await expect(table(page, 'Indicadores de Deportivo Ficticio')).toBeVisible();
  await expect(page.getByRole('img', { name: /Atlético Inventado y Deportivo Ficticio/ }).locator('svg')).toBeVisible();
  await expect(rows(page, 'Partidos de Atlético Inventado')).toHaveCount(played + 1);
});

test('search a player and open their page', async ({ page }) => {
  await page.goto('/players');
  await page.getByRole('searchbox', { name: 'Buscar jugador' }).fill('inventado');
  const found = page.getByRole('list', { name: 'Jugadores encontrados' });
  await expect(found.getByRole('listitem')).toHaveCount(4);
  await found.getByRole('link', { name: 'Jugador Inventado Dos' }).click();
  await expect(page).toHaveURL(/q=inventado&player=2/);
  await expect(page.getByRole('heading', { level: 2, name: 'Jugador Inventado Dos' })).toBeVisible();
  await expect(rows(page, 'Estadísticas del jugador')).toHaveCount(6);
});

test('compare models on each split and read their calibration', async ({ page }) => {
  await page.goto('/models');
  await expect(table(page, 'Comparación: LogLoss, Validación (2023/24), Todas las ligas')).toBeVisible();
  await select(page, 'Evaluación').selectOption('test');
  await expect(page).toHaveURL(/split=test/);
  const compared = rows(page, 'Comparación: LogLoss, Test (2024/25), Todas las ligas');
  await expect(compared.nth(2)).toContainText('0,9900');
  const calibration = rows(page, 'Calibración de M1 · Elo: Local');
  await expect(calibration).toHaveCount(11);
  await expect(calibration.nth(3).getByRole('cell')).toHaveText(['210', '25,0 %', '22,0 %', '']);
  await select(page, 'Comparar con').selectOption('m2-x');
  await expect(table(page, 'Calibración de M2 · Poisson: Local')).toBeVisible();
  await expect(page.getByRole('img', { name: /^Calibración/ }).locator('svg')).toContainText('M2 · Poisson');
});

test('a job is confirmed, queued, followed until it ends and then left alone', async ({ page }) => {
  await page.clock.install();
  const sent: string[] = [];
  let polls = 0;
  page.on('request', (request) => {
    if (request.method() === 'POST') sent.push(request.postData()!);
    else if (request.url().includes('/api/v1/jobs/')) polls += 1;
  });
  await page.goto('/data');
  await page.getByRole('button', { name: 'Recalcular métricas' }).click();
  await expect(page.getByRole('group', { name: 'Confirmar: Recalcular métricas' })).toBeVisible();
  expect(sent).toEqual([]);
  await page.getByRole('button', { name: 'Confirmar y encolar' }).dblclick();
  const jobs = page.getByRole('list', { name: 'Trabajos pedidos en esta página' });
  await expect(jobs).toContainText('En cola');
  await expect(jobs).toHaveAttribute('aria-live', 'polite');
  await page.clock.runFor(2_100);
  await expect(jobs).toContainText('En curso');
  await page.clock.runFor(2_100);
  await expect(jobs).toContainText('Terminado');
  await page.clock.runFor(30_000);
  // A round trip of the page: any poll the clock set off has been seen by now.
  await page.evaluate(() => fetch('/api/v1/health'));
  expect(polls).toBe(3);
  expect(sent).toHaveLength(1);
});

test('an unanswered job request keeps its key and blocks other jobs meanwhile', async ({ page, guard }) => {
  guard.allow(/ERR_FAILED/);
  const keys: string[] = [];
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await override(page, '/jobs', async (route) => {
    keys.push(route.request().postDataJSON().idempotency_key);
    if (keys.length > 1) return route.continue();
    await held;
    return route.abort();
  });
  await page.goto('/data');
  const other = page.getByRole('button', { name: 'Reconstruir features' });
  await page.getByRole('button', { name: 'Recalcular métricas' }).click();
  await page.getByRole('button', { name: 'Confirmar y encolar' }).click();
  await expect(other).toBeDisabled();
  release();
  await expect(page.getByRole('alert')).toContainText('network_error');
  await expect(other).toBeEnabled();
  await page.getByRole('button', { name: 'Recalcular métricas' }).click();
  await page.getByRole('button', { name: 'Confirmar y encolar' }).click();
  await expect(page.getByRole('list', { name: 'Trabajos pedidos en esta página' })).toBeVisible();
  expect(keys).toHaveLength(2);
  expect(keys[1]).toBe(keys[0]);
});

test('with jobs disabled the page says how to enable them', async ({ page, guard }) => {
  guard.allow(/status of 403/);
  await override(page, '/jobs', (route) => {
    const reply = failure(403, 'jobs_disabled');
    return route.fulfill({ status: reply.status, json: reply.body });
  });
  await page.goto('/data');
  await page.getByRole('button', { name: 'Reconstruir features' }).click();
  await page.getByRole('button', { name: 'Confirmar y encolar' }).click();
  await expect(page.getByRole('alert')).toContainText('JOBS_ENABLED=true');
  await expect(page.getByRole('list', { name: 'Trabajos pedidos en esta página' })).toHaveCount(0);
});
