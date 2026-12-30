import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { failure, renderApp, stubApi, type Handler, type Reply } from '../../test/api';
import * as synthetic from '../../test/players';

const stub = (handler: Handler = () => undefined) =>
  stubApi((url) => handler(url) ?? synthetic.playerReplies(url));
const box = () => screen.findByRole('searchbox', { name: 'Buscar jugador' }) as Promise<HTMLInputElement>;
const type = async (value: string) => fireEvent.change(await box(), { target: { value } });
const results = () => screen.findByRole('list', { name: 'Jugadores encontrados' });
const detail = () => screen.findByRole('region', { name: 'Jugador Repetido' });
const rowsOf = (table: HTMLElement) =>
  within(table).getAllByRole('row').map((row) => [...row.children].map((cell) => cell.textContent));
const asked = (api: ReturnType<typeof stubApi>) =>
  api.to('/players').map((url) => url.searchParams.get('search'));

test('explains the minimum length and asks nothing until then', async () => {
  const api = stub();
  renderApp('/players');
  await type('j');
  expect(screen.getByText(/al menos 2 caracteres/)).toBeTruthy();
  await new Promise((done) => setTimeout(done, 400));
  expect(api.to('/players')).toEqual([]);
  expect(screen.queryByRole('list', { name: 'Jugadores encontrados' })).toBeNull();
});

test('waits for the typing to stop and keeps the text in the URL', async () => {
  const api = stub();
  const router = renderApp('/players');
  for (const value of ['re', 'rep', 'repe']) await type(value);
  await results();
  expect(asked(api)).toEqual(['repe']);
  expect(router.state.location.search).toBe('?q=repe');
  expect(router.state.historyAction).toBe('REPLACE');
});

test('a late answer never replaces a newer search', async () => {
  let release: (reply: Reply) => void = () => {};
  const signals: string[] = [];
  stub((url) => {
    if (url.pathname !== '/api/v1/players') return;
    const search = url.searchParams.get('search')!;
    signals.push(search);
    if (search === 'slow') return new Promise<Reply>((resolve) => { release = resolve; });
    return { body: synthetic.found([synthetic.player(7, 'Nombre Nuevo', '', 0)]) };
  });
  renderApp('/players');
  await type('slow');
  await waitFor(() => expect(signals).toEqual(['slow']));
  await type('nuevo');
  expect(await screen.findByRole('link', { name: 'Nombre Nuevo' })).toBeTruthy();
  release({ body: synthetic.found([synthetic.player(8, 'Nombre Viejo', '', 0)]) });
  await new Promise((done) => setTimeout(done, 50));
  expect(screen.queryByRole('link', { name: 'Nombre Viejo' })).toBeNull();
  expect(screen.getByRole('link', { name: 'Nombre Nuevo' })).toBeTruthy();
});

test('players of the same name are told apart and empty pages are announced', async () => {
  stub();
  renderApp('/players?q=repetido');
  const items = within(await results()).getAllByRole('listitem');
  expect(items.map((item) => item.textContent)).toEqual([
    'Jugador Repetidon.º 100 · Estadísticas en 3 partidos' +
      'Equipo actual: Club Sintético A (última planilla: 11/01/2025)',
    'Jugador Repetidon.º 101 · Sin estadísticas recopiladas' +
      'Sin partidos esta temporada en las competiciones cargadas' +
      'Historial: Club Sintético C (2024/25, 2023/24)',
  ]);
  expect(screen.getByText(/un fichaje aparece con su primera planilla/)).toBeTruthy();
  expect(within(items[0]).getByRole('link').getAttribute('href')).toBe('/players?q=repetido&player=100');
  expect((await box()).value).toBe('repetido');
});

test('no results, more pages and errors', async () => {
  let down = true;
  const api = stub((url) => {
    if (url.pathname !== '/api/v1/players') return;
    if (url.searchParams.get('search') === 'nadie') return { body: synthetic.found([]) };
    if (url.searchParams.get('search') === 'roto' && down) return failure(404, 'not_found', 'req-p-1');
    const second = url.searchParams.has('cursor');
    return { body: synthetic.found([synthetic.player(second ? 2 : 1, `Nombre ${second ? 'B' : 'A'}`, '', 1)], second ? null : 'more') };
  });
  renderApp('/players?q=nom');
  fireEvent.click(await screen.findByRole('button', { name: 'Cargar más jugadores' }));
  await screen.findByRole('link', { name: 'Nombre B' });
  expect(api.to('/players').at(-1)?.searchParams.get('cursor')).toBe('more');
  expect(screen.queryByRole('button', { name: 'Cargar más jugadores' })).toBeNull();
  await type('nadie');
  expect(await screen.findByText('Ningún jugador coincide con la búsqueda.')).toBeTruthy();
  await type('roto');
  const alert = await screen.findByRole('alert');
  expect(alert.textContent).toContain('req-p-1');
  down = false;
  fireEvent.click(within(alert).getByRole('button', { name: 'Reintentar' }));
  await screen.findByRole('link', { name: 'Nombre A' });
});

test('the detail equals the payload, with n and minutes, and no invented zero', async () => {
  const api = stub();
  renderApp('/players?player=100');
  const section = await detail();
  const table = await within(section).findByRole('table', { name: 'Estadísticas del jugador' });
  expect(rowsOf(table)).toEqual([
    ['Estadística', 'Total', 'Promedio por partido', 'Por 90 minutos'],
    ['Partidos como capitán', '1', 'No aplica', 'No aplica'],
    ['Valoración del proveedor', 'No se suma', '6,55n = 2', 'No aplica'],
    ['Goles', 'Sin dato', 'Sin daton = 0', 'Sin daton = 0'],
    ['Pases', '90', '30,00n = 3', '45,00n = 2 · 180 min'],
    ['Tiros', '0', '0,00n = 1', '0,00n = 1 · 90 min'],
  ]);
  expect(section.textContent).toContain('Partidos con datos3');
  expect(section.textContent).toContain('Minutos180n = 2 · promedio 90 por partido');
  expect(section.textContent).toContain('Fuente: API-Football');
  const notice = within(section).getByRole('note', { name: 'Muestra pequeña' }).textContent;
  expect(notice).toContain('3 partidos');
  expect(notice).toContain('en 4 partidos');
  expect(section.textContent).toContain('promedios pueden quedar altos');
  // All seasons unless one is chosen: the few collected matches must not hide.
  expect(api.to('/players/100/metrics')[0].search).toBe('');
});

test('the detail says the current team apart from the history', async () => {
  stub();
  renderApp('/players?player=100');
  const section = await detail();
  expect(section.textContent).toContain(
    'Equipo actual: Club Sintético A (última planilla: 11/01/2025)',
  );
  expect(section.textContent).toContain('Historial: Club Sintético C (2024/25, 2023/24)');
});

test('a player without statistics says so, and why', async () => {
  const empty = { total: null, n: 0 };
  let availability = 'empty';
  stub((url) =>
    url.pathname === '/api/v1/players/100/metrics'
      ? { body: { ...synthetic.playerMetrics, availability, matches: 0, minutes: empty, statistics: [] } }
      : undefined);
  renderApp('/players?player=100');
  let section = await detail();
  await waitFor(() => expect(section.textContent).toContain('este jugador no figura'));
  expect(section.textContent).toContain('No recopilado');
  expect(within(section).queryByRole('table')).toBeNull();
  expect(section.textContent).not.toMatch(/Minutos0/);
});

test('nothing collected at all is told apart from a player left out', async () => {
  stub((url) =>
    url.pathname === '/api/v1/players/100/metrics'
      ? {
          body: {
            ...synthetic.playerMetrics, availability: 'not_collected', matches: 0,
            minutes: { total: null, n: 0 }, statistics: [], coverage: { fixtures_collected: 0 },
          },
        }
      : undefined);
  renderApp('/players?player=100');
  const section = await detail();
  await waitFor(() => expect(section.textContent).toContain('ningún partido de estos filtros tiene estadísticas'));
});

test('player and filters live in the URL, with back and forward', async () => {
  const api = stub();
  const router = renderApp('/players?q=repetido');
  fireEvent.click(within(await results()).getAllByRole('link')[0]);
  await detail();
  expect(router.state.location.search).toBe('?q=repetido&player=100');
  const season = screen.getByRole('combobox', { name: 'Temporada' }) as HTMLSelectElement;
  expect(season.value).toBe('all');
  expect(screen.queryByRole('combobox', { name: 'Competición' })).toBeNull();
  fireEvent.change(season, { target: { value: '2023' } });
  await waitFor(() => expect(api.to('/players/100/metrics').at(-1)?.searchParams.get('season')).toBe('2023'));
  await router.navigate(-1);
  await waitFor(() => expect(season.value).toBe('all'));
  await router.navigate(-1);
  await waitFor(() => expect(screen.queryByRole('region', { name: 'Jugador Repetido' })).toBeNull());
  expect((await box()).value).toBe('repetido');
  await router.navigate(1);
  await detail();
});

test('choosing a player while typing keeps the choice', async () => {
  stub();
  const router = renderApp('/players?q=repetido');
  const links = within(await results()).getAllByRole('link');
  await type('repetidos');
  fireEvent.click(links[0]);
  await waitFor(() => expect(router.state.location.search).toBe('?q=repetidos&player=100'));
});

test('an unknown player or a bad id is said without retry', async () => {
  const api = stub((url) =>
    url.pathname === '/api/v1/players/999/metrics' ? failure(404, 'not_found') : undefined);
  const router = renderApp('/players?player=999');
  expect(await screen.findByText('No hay ningún jugador con esta dirección.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Reintentar' })).toBeNull();
  const before = api.calls.length;
  await router.navigate('/players?player=abc');
  await waitFor(() => expect(screen.getByText('No hay ningún jugador con esta dirección.')).toBeTruthy());
  expect(api.calls.slice(before).filter((url) => url.pathname.endsWith('/metrics'))).toEqual([]);
});

test('no photo, no image and no external address reaches the page', async () => {
  const photo = 'https://images.example.invalid/face.png';
  stub((url) =>
    url.pathname === '/api/v1/players'
      ? { body: synthetic.found([{ ...synthetic.homonyms.items[0], photo } as never]) }
      : undefined);
  renderApp('/players?q=repetido&player=100');
  await detail();
  await results();
  expect(document.querySelectorAll('img, picture, image, iframe, [src], [srcset]')).toHaveLength(0);
  expect(document.body.innerHTML).not.toMatch(/https?:\/\/|url\(/);
});
