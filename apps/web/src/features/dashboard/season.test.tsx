import { screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type { Schemas } from '../../lib/api';
import { leagues, renderApp, stubApi } from '../../test/api';
import { detail } from '../../test/match';

// The clock is fixed: nothing here depends on the day the tests run.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-12-01T12:00:00Z'));
});
afterEach(() => {
  vi.useRealTimers();
});

const [first, second] = leagues.items;
const current = (last: string | null): Schemas['SeasonCoverage'] => ({
  season: '2026',
  fixtures: 10,
  first_kickoff_at: null,
  last_kickoff_at: '2027-05-30T20:00:00Z',
  last_result_at: last,
  coverage: {},
});

function stubSeason(one: string | null, two: string | null) {
  const items = [
    { ...first, seasons: [...first.seasons, current(one)] },
    { ...second, seasons: [current(two)] },
  ];
  return stubApi((url) =>
    url.pathname === '/api/v1/leagues' ? { body: { ...leagues, items } } : undefined,
  );
}

const notice = () => screen.findByRole('note', { name: 'Temporada en curso' });
const option = () => screen.getByRole('option', { name: '2026/27 · En curso' });

test('one competition gives the date of its own last result, in Bogota time', async () => {
  stubSeason('2026-11-08T01:30:00Z', '2026-10-01T20:00:00Z');
  renderApp('/dashboard?league=1');
  expect((await notice()).textContent).toBe(
    'Temporada 2026/27 en curso. Último resultado guardado: partido del 07/11/2026, 20:30 ' +
      '(hora de Bogotá). Puede que falten partidos posteriores.',
  );
  expect(option()).toBeTruthy();
});

test('all competitions give the oldest of their last results', async () => {
  stubSeason('2026-11-08T01:30:00Z', '2026-10-01T20:00:00Z');
  renderApp('/dashboard');
  expect((await notice()).textContent).toBe(
    'Temporada 2026/27 en curso. Cada competición con resultados guardados llega al menos ' +
      'hasta el 01/10/2026, 15:00 (hora de Bogotá). Puede que falten partidos posteriores.',
  );
});

test('a competition without results is said, not given a date', async () => {
  stubSeason('2026-11-08T01:30:00Z', null);
  renderApp('/dashboard');
  expect((await notice()).textContent).toContain('hasta el 07/11/2026, 20:30');
  expect((await notice()).textContent).toContain(
    'Hay competiciones sin resultados guardados en esta temporada.',
  );
});

test('a competition with no match in the season counts as without results', async () => {
  const items = [{ ...first, seasons: [current('2026-11-08T01:30:00Z')] }, second];
  stubApi((url) =>
    url.pathname === '/api/v1/leagues' ? { body: { ...leagues, items } } : undefined,
  );
  renderApp('/dashboard');
  expect((await notice()).textContent).toContain(
    'Hay competiciones sin resultados guardados en esta temporada.',
  );
});

test.each([
  ['/dashboard?league=2', '2026-11-08T01:30:00Z', 'de esta competición en esta temporada'],
  ['/dashboard', null, 'de esta temporada'],
])('without any result there is no date: %s', async (path, one, what) => {
  stubSeason(one, null);
  renderApp(path);
  expect((await notice()).textContent).toBe(
    `Temporada 2026/27 en curso. No hay resultados guardados ${what}. Puede que falten partidos.`,
  );
});

test('teams carries the same notice', async () => {
  stubSeason('2026-11-08T01:30:00Z', '2026-10-01T20:00:00Z');
  renderApp('/teams?league=1');
  expect((await notice()).textContent).toContain('07/11/2026, 20:30');
  expect(option()).toBeTruthy();
});

test.each(['/dashboard?season=2024', '/dashboard?season=all', '/teams?season=2023'])(
  'no notice for another choice: %s',
  async (path) => {
    stubSeason('2026-11-08T01:30:00Z', null);
    renderApp(path);
    await screen.findByRole('combobox', { name: 'Temporada' });
    expect(screen.queryByRole('note', { name: 'Temporada en curso' })).toBeNull();
  },
);

test('the match header names the season in progress', async () => {
  stubApi((url) =>
    url.pathname === '/api/v1/fixtures/1'
      ? { body: { ...detail(), season: '2026' } }
      : undefined,
  );
  renderApp('/fixtures/1');
  const header = await screen.findByRole('region', { name: 'Resultado' });
  expect(header.textContent).toContain('Temporada 2026/27 · En curso');
});

test('the coverage table names the season in progress', async () => {
  const row = {
    league: { id: 1, name: 'Liga Sintética' },
    season: '2026',
    fixtures: 10,
    coverage: {},
  };
  const meta = { as_of: leagues.as_of, source: leagues.source, freshness: leagues.freshness };
  stubApi((url) =>
    url.pathname === '/api/v1/data/coverage'
      ? { body: { ...meta, items: [row], next_cursor: null } }
      : undefined,
  );
  renderApp('/data');
  expect(await screen.findByRole('cell', { name: '2026/27 · En curso' })).toBeTruthy();
});
