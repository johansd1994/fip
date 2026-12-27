import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import {
  failure, fixtures, match, metrics, renderApp, stubApi, type Reply,
} from '../../test/api';
import { createQueryClient } from '../../lib/query';

const select = (name: string) => screen.getByRole('combobox', { name }) as HTMLSelectElement;
const card = (title: string) => screen.getByRole('group', { name: title });
const table = () => screen.findByRole('table', { name: 'Partidos' });
const choose = (name: string, value: string) =>
  fireEvent.change(select(name), { target: { value } });

test('opens on the latest season that has matches, with no invented aggregate', async () => {
  const api = stubApi();
  renderApp();
  await table();
  expect(select('Temporada').value).toBe('2024');
  expect(api.to('/fixtures')[0].searchParams.get('season')).toBe('2024');
  expect(api.to('/fixtures')[0].searchParams.has('league_id')).toBe(false);
  expect(screen.getByText(/Elige una competición para ver sus indicadores/)).toBeTruthy();
  expect(api.calls.some((url) => url.pathname.endsWith('/metrics'))).toBe(false);
});

test('shows the numbers of the payload with their denominator', async () => {
  const api = stubApi();
  renderApp('/dashboard?league=1&season=2023');
  await screen.findByRole('group', { name: 'Partidos' });
  const text = (title: string) => card(title).textContent;
  expect(text('Partidos')).toContain('1.234');
  expect(text('Partidos')).toContain('de 1.240 con estos filtros');
  expect(text('Victorias locales')).toContain('600');
  expect(text('Empates')).toContain('334');
  expect(text('Victorias visitantes')).toContain('300');
  expect(text('Goles')).toContain('3.456');
  expect(text('Goles por partido')).toContain('2,80');
  expect(text('Goles por partido')).toContain('Local 1,55 · Visitante 1,25');
  expect(text('Goles por partido')).toContain('n = 1.234');
  // A recorded zero is a zero; a missing value is never one.
  expect(text('Tiros por partido')).toContain('0,00');
  expect(text('Tiros por partido')).toContain('Sólo 3 de 1.234 partidos');
  expect(text('xG por partido')).toContain('No recopilado');
  expect(text('xG por partido')).toContain('n = 0');
  expect(text('xG por partido')).not.toMatch(/0,00/);
  const [query] = api.to('/leagues/1/metrics');
  expect(query.searchParams.get('season')).toBe('2023');
});

test('without finished matches the indicators say so instead of zero', async () => {
  const empty = { value: null, n: 0 };
  const kpis = {
    matches: 0, home_wins: null, draws: null, away_wins: null, goals: null,
    goals_avg: empty, home_goals_avg: empty, away_goals_avg: empty,
    shots_avg: empty, xg_avg: empty,
  };
  const coverage = { fixtures: 0, with_metrics: 0, with_shots: 0, with_xg: 0 };
  stubApi((url) => {
    if (url.pathname.endsWith('/metrics')) return { body: { ...metrics, kpis, coverage } };
    if (url.pathname.endsWith('/fixtures')) return { body: fixtures([]) };
  });
  renderApp('/dashboard?league=1');
  expect(await screen.findByText('No hay partidos con estos filtros.')).toBeTruthy();
  expect(await screen.findByText('No hay partidos terminados con estos filtros.')).toBeTruthy();
  expect(screen.queryByRole('group', { name: 'Goles' })).toBeNull();
});

test('lists matches in Bogota time with status, score and link', async () => {
  stubApi((url) => {
    if (url.pathname !== '/api/v1/fixtures') return;
    return {
      body: fixtures([
        match(1),
        match(2, { status: 'PEN', score: { home: 1, away: 1 } }),
        match(3, { status: 'CANC', score: null }),
      ]),
    };
  });
  renderApp();
  const rows = within(await table()).getAllByRole('row').slice(1);
  expect(rows[0].textContent).toContain('17/08/2024, 20:30');
  expect(rows[0].textContent).toContain('Finalizado');
  expect(rows[0].textContent).toContain('Liga Sintética · Jornada 3');
  const link = within(rows[0]).getByRole('link');
  expect(link.getAttribute('href')).toBe('/fixtures/1');
  expect(link.getAttribute('aria-label')).toBe('Local Sintético 1 2, Visita Sintética 1 0');
  expect(rows[1].textContent).toContain('Definido por penales');
  expect(rows[1].textContent).toContain('Marcador a los 90 minutos');
  expect(rows[0].textContent).not.toContain('Marcador a los 90 minutos');
  expect(rows[2].textContent).toContain('Cancelado');
  expect(within(rows[2]).getByRole('link').getAttribute('aria-label')).toContain('sin marcador');
  expect(screen.getByText(/Horas de Bogotá/)).toBeTruthy();
  expect(screen.getByText(/Fuente: API-Football/).textContent).toContain('15/01/2025, 07:00');
});

test('the score of an unfinished match is marked as provisional in the list', async () => {
  stubApi((url) =>
    url.pathname === '/api/v1/fixtures'
      ? { body: fixtures([match(1), match(2, { status: '2H' }), match(3, { status: 'NS', score: null })]) }
      : undefined);
  renderApp();
  const rows = within(await table()).getAllByRole('row');
  expect(rows[1].textContent).not.toContain('Marcador a los 90 minutos');
  expect(rows[1].textContent).not.toContain('provisional');
  expect(rows[2].textContent).toContain('Marcador provisional');
  expect(within(rows[2]).getByRole('link').getAttribute('aria-label')).toContain('marcador provisional');
  expect(rows[3].textContent).not.toContain('provisional');
});

test('an awarded score has its own label in the list', async () => {
  stubApi((url) =>
    url.pathname === '/api/v1/fixtures'
      ? { body: fixtures([match(1, { status: 'AWD' }), match(2, { status: 'WO' })]) }
      : undefined);
  renderApp();
  const rows = within(await table()).getAllByRole('row').slice(1);
  for (const row of rows) {
    expect(row.textContent).toContain('Adjudicado, no jugado a 90 minutos');
    expect(row.textContent).not.toContain('provisional');
    const label = within(row).getByRole('link').getAttribute('aria-label');
    expect(label).toContain('resultado adjudicado, no jugado a 90 minutos');
  }
});

test('filters live in the URL and back and forward restore them', async () => {
  const api = stubApi();
  const router = renderApp();
  await table();
  choose('Competición', '1');
  await screen.findByRole('group', { name: 'Partidos' });
  choose('Temporada', '2023');
  await waitFor(() => expect(api.to('/leagues/1/metrics').at(-1)?.searchParams.get('season')).toBe('2023'));
  expect(router.state.location.search).toBe('?league=1&season=2023');
  await router.navigate(-1);
  await waitFor(() => expect(select('Temporada').value).toBe('2024'));
  expect(router.state.location.search).toBe('?league=1');
  await router.navigate(-1);
  await waitFor(() => expect(select('Competición').value).toBe(''));
  await router.navigate(1);
  await waitFor(() => expect(select('Competición').value).toBe('1'));
});

test('date filters are Bogota days sent as inclusive UTC instants', async () => {
  const api = stubApi();
  const router = renderApp('/dashboard?league=1');
  await table();
  fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '2024-08-01' } });
  fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: '2024-08-17' } });
  fireEvent.click(screen.getByRole('button', { name: 'Aplicar fechas' }));
  await waitFor(() => expect(router.state.location.search).toBe('?league=1&from=2024-08-01&to=2024-08-17'));
  for (const path of ['/fixtures', '/leagues/1/metrics']) {
    await waitFor(() => expect(api.to(path).at(-1)?.searchParams.get('to')).toBe('2024-08-18T04:59:59.999Z'));
    expect(api.to(path).at(-1)?.searchParams.get('from')).toBe('2024-08-01T05:00:00.000Z');
  }
  fireEvent.click(screen.getByRole('button', { name: 'Quitar fechas' }));
  await waitFor(() => expect(router.state.location.search).toBe('?league=1'));
  expect((screen.getByLabelText('Desde') as HTMLInputElement).value).toBe('');
});

test('an impossible date range is explained and not requested', async () => {
  const api = stubApi();
  renderApp('/dashboard?league=1&from=2024-09-01&to=2024-08-01');
  expect((await screen.findByRole('alert')).textContent).toContain('La fecha «Desde» es posterior');
  expect(api.to('/fixtures')).toEqual([]);
  expect(api.to('/leagues/1/metrics')).toEqual([]);
});

test('all seasons sends no season', async () => {
  const api = stubApi();
  renderApp('/dashboard?season=all');
  await table();
  expect(select('Temporada').value).toBe('all');
  expect(api.to('/fixtures')[0].searchParams.has('season')).toBe(false);
});

test('loads further pages and starts over when a filter changes', async () => {
  const api = stubApi((url) => {
    if (url.pathname !== '/api/v1/fixtures') return;
    const second = url.searchParams.get('cursor') === 'page-2';
    const league = url.searchParams.has('league_id');
    return { body: fixtures([match(second ? 2 : league ? 3 : 1)], second ? null : 'page-2') };
  });
  renderApp();
  await table();
  fireEvent.click(screen.getByRole('button', { name: 'Cargar más partidos' }));
  await waitFor(async () => expect(within(await table()).getAllByRole('row')).toHaveLength(3));
  expect(screen.queryByRole('button', { name: 'Cargar más partidos' })).toBeNull();
  choose('Competición', '1');
  await screen.findByRole('link', { name: /Local Sintético 3/ });
  expect(within(await table()).getAllByRole('row')).toHaveLength(2);
  const filtered = api.to('/fixtures').filter((url) => url.searchParams.has('league_id'));
  expect(filtered.every((url) => !url.searchParams.has('cursor'))).toBe(true);
});

test('a cursor that no longer applies restarts the list from the first page', async () => {
  // The refusal stays: only a request without cursor can get the list back.
  const api = stubApi((url) => {
    if (url.pathname !== '/api/v1/fixtures') return;
    if (url.searchParams.has('cursor')) return failure(422, 'invalid_cursor');
    return { body: fixtures([match(1)], 'page-2') };
  });
  renderApp();
  await table();
  fireEvent.click(screen.getByRole('button', { name: 'Cargar más partidos' }));
  expect((await screen.findByRole('alert')).textContent).toContain('invalid_cursor');
  expect(within(await table()).getAllByRole('row')).toHaveLength(2);
  const before = api.to('/fixtures').length;
  fireEvent.click(screen.getByRole('button', { name: 'Reintentar' }));
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
  const after = api.to('/fixtures').slice(before);
  expect(after).toHaveLength(1);
  expect(after[0].searchParams.has('cursor')).toBe(false);
});

test('retrying a failed background refetch repeats the refetch, not the next page', async () => {
  let down = false;
  const api = stubApi((url) => {
    if (url.pathname !== '/api/v1/fixtures') return;
    if (down) return failure(404, 'not_found');
    return { body: fixtures([match(1)], url.searchParams.has('cursor') ? null : 'page-2') };
  });
  const client = createQueryClient({ retryDelay: 0 });
  renderApp('/dashboard', client);
  await table();
  down = true;
  await client.refetchQueries({ queryKey: ['fixtures'] });
  await screen.findByRole('alert');
  down = false;
  const before = api.to('/fixtures').length;
  fireEvent.click(screen.getByRole('button', { name: 'Reintentar' }));
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
  const after = api.to('/fixtures').slice(before);
  expect(after.map((url) => url.searchParams.get('cursor'))).toEqual([null]);
  expect(within(await table()).getAllByRole('row')).toHaveLength(2);
});

test('retrying a failed next page asks for that page only', async () => {
  let down = true;
  const api = stubApi((url) => {
    if (url.pathname !== '/api/v1/fixtures') return;
    if (!url.searchParams.has('cursor')) return { body: fixtures([match(1)], 'page-2') };
    if (down) return failure(404, 'not_found');
    return { body: fixtures([match(2)]) };
  });
  renderApp();
  await table();
  fireEvent.click(screen.getByRole('button', { name: 'Cargar más partidos' }));
  await screen.findByRole('alert');
  down = false;
  const before = api.to('/fixtures').length;
  fireEvent.click(screen.getByRole('button', { name: 'Reintentar' }));
  await waitFor(async () => expect(within(await table()).getAllByRole('row')).toHaveLength(3));
  const after = api.to('/fixtures').slice(before);
  expect(after.map((url) => url.searchParams.get('cursor'))).toEqual(['page-2']);
});

test.each([
  ['leagues', 'competiciones'],
  ['league-metrics', 'indicadores'],
])('a failed refetch of %s keeps what was on screen', async (key, name) => {
  let down = false;
  stubApi((url) => {
    const asked = key === 'leagues' ? '/api/v1/leagues' : '/api/v1/leagues/1/metrics';
    if (down && url.pathname === asked) return failure(404, 'not_found', 'req-refresh-1');
  });
  const client = createQueryClient({ retryDelay: 0 });
  renderApp('/dashboard?league=1', client);
  await screen.findByRole('group', { name: 'Goles' });
  await table();
  down = true;
  await client.refetchQueries({ queryKey: [key] });
  const alert = await screen.findByRole('alert');
  expect(alert.textContent).toContain(`No se pudo actualizar la consulta de ${name}`);
  expect(alert.textContent).toContain('req-refresh-1');
  expect(screen.getByRole('group', { name: 'Goles' })).toBeTruthy();
  expect(select('Competición').value).toBe('1');
  down = false;
  fireEvent.click(within(alert).getByRole('button', { name: 'Reintentar' }));
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
});

test('shows loading, then an error with the request id and a working retry', async () => {
  let release: (reply: Reply) => void = () => {};
  let calls = 0;
  const api = stubApi((url) => {
    if (url.pathname !== '/api/v1/fixtures') return;
    calls += 1;
    if (calls === 1) return new Promise<Reply>((resolve) => { release = resolve; });
  });
  renderApp();
  await waitFor(() => expect(calls).toBe(1));
  expect(screen.getByText('Cargando partidos…')).toBeTruthy();
  release(failure(404, 'not_found', 'req-visible-7'));
  const alert = await screen.findByRole('alert');
  expect(alert.textContent).toContain('Fallo sintético not_found.');
  expect(alert.textContent).toContain('req-visible-7');
  expect(api.to('/fixtures')).toHaveLength(1); // no retry on a 4xx
  fireEvent.click(within(alert).getByRole('button', { name: 'Reintentar' }));
  await table();
});

test('retries an unavailable database before giving up', async () => {
  const api = stubApi((url) =>
    url.pathname === '/api/v1/leagues' ? failure(503, 'database_unavailable') : undefined);
  renderApp();
  await screen.findByRole('alert');
  expect(api.to('/leagues')).toHaveLength(3);
});

test('warns when the stored data is behind', async () => {
  stubApi((url) =>
    url.pathname === '/api/v1/fixtures'
      ? { body: { ...fixtures([match(1)]), freshness: { status: 'stale', observed_at: null } } }
      : undefined);
  renderApp();
  await table();
  expect(screen.getByRole('status', { name: 'Datos desactualizados' })).toBeTruthy();
});

test('reads every page of competitions', async () => {
  const api = stubApi((url) => {
    if (url.pathname !== '/api/v1/leagues' || url.searchParams.has('cursor')) return;
    return { body: { ...fixtures([]), next_cursor: 'more', items: [] } };
  });
  renderApp();
  await table();
  expect(api.to('/leagues')).toHaveLength(2);
  expect(select('Temporada').value).toBe('2024');
});

test('a league the API does not list is not a filter', async () => {
  const api = stubApi();
  renderApp('/dashboard?league=999');
  await table();
  expect(select('Competición').value).toBe('');
  expect(api.to('/fixtures')[0].searchParams.has('league_id')).toBe(false);
  expect(api.to('/leagues/999/metrics')).toEqual([]);
});
