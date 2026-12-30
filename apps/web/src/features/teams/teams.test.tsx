import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, expect, test, vi } from 'vitest';
import { failure, renderApp, stubApi, type Handler } from '../../test/api';
import * as synthetic from '../../test/teams';

const drawn = vi.hoisted(() => ({
  options: [] as any[],
  themes: [] as (string | undefined)[],
  broken: false,
  disposed: 0,
  resized: 0,
}));
vi.mock('../../components/chart/echarts', () => ({
  init: () => {
    if (drawn.broken) throw new Error('synthetic chart failure');
    return {
      setOption: (option: any) => {
        drawn.options.push(option);
        drawn.themes.push(document.documentElement.dataset.theme);
      },
      resize: () => {
        drawn.resized += 1;
      },
      dispose: () => {
        drawn.disposed += 1;
      },
    };
  },
}));

beforeEach(() => {
  drawn.options.length = 0;
  drawn.themes.length = 0;
  drawn.broken = false;
  drawn.disposed = 0;
  drawn.resized = 0;
});

const stub = (handler: Handler = () => undefined) =>
  stubApi((url) => handler(url) ?? synthetic.teamReplies(url));
const rowsOf = (table: HTMLElement) =>
  within(table).getAllByRole('row').map((row) => [...row.children].map((cell) => cell.textContent));
const table = (name: string) => screen.findByRole('table', { name });
const A = 'Club Sintético A';
const B = 'Club Sintético B';
const select = (name: string) => screen.getByRole('combobox', { name }) as HTMLSelectElement;
const warnings = () => screen.queryByRole('note', { name: 'Advertencias de la comparación' });

test('asks for a team before reading any metrics', async () => {
  const api = stub();
  renderApp('/teams');
  expect(await screen.findByText('Elige un equipo para ver sus indicadores.')).toBeTruthy();
  await waitFor(() => expect(api.to('/teams')).toHaveLength(1));
  expect(api.to('/teams')[0].searchParams.get('season')).toBe('2024');
  expect(api.calls.some((url) => url.pathname.endsWith('/metrics'))).toBe(false);
  expect(document.title).toBe('Equipos · FIP');
});

test('indicators equal the series, split by home and away, with n', async () => {
  stub();
  renderApp('/teams?team=10');
  expect(rowsOf(await table(`Indicadores de ${A}`))).toEqual([
    ['Indicador', 'Total', 'Local', 'Visitante'],
    ['Partidos', '7', '4', '3'],
    ['Victorias', '4', '3', '1'],
    ['Empates', '2', '0', '2'],
    ['Derrotas', '1', '1', '0'],
    ['Puntos', '14', '9', '5'],
    ['Puntos por partido', '2,00n = 7', '2,25n = 4', '1,67n = 3'],
    ['Goles a favor', '13', '7', '6'],
    ['Goles en contra', '6', '2', '4'],
    ['Goles a favor por partido', '1,86n = 7', '1,75n = 4', '2,00n = 3'],
    ['Goles en contra por partido', '0,86n = 7', '0,50n = 4', '1,33n = 3'],
    // A recorded zero is a zero; a missing value is never one.
    ['Tiros por partido', '5,00n = 2', '10,00n = 1', '0,00n = 1'],
    ['xG por partido', 'No recopiladon = 0', 'No recopiladon = 0', 'No recopiladon = 0'],
  ]);
  const section = screen.getByRole('region', { name: A });
  expect(section.textContent).toContain('Sólo 2 de 7 partidos tienen tiros');
  expect(section.textContent).toContain('1 partido guardado con estos filtros no tiene métricas');
  expect(section.textContent).toContain('Fuente: API-Football · Datos al 15/01/2025, 07:00');
  expect(section.textContent).toContain('a 90 minutos');
});

test('mixed competitions are said and split, and filtering uses the series', async () => {
  const api = stub();
  const router = renderApp('/teams?team=10');
  expect(rowsOf(await table(`Por competición de ${A}`))).toEqual([
    ['Competición', 'Partidos', 'G-E-P', 'Puntos por partido'],
    ['Liga Sintética', '5', '3-1-1', '2,00n = 5'],
    ['Copa Sintética', '2', '1-1-0', '2,00n = 2'],
  ]);
  expect(screen.getByRole('region', { name: A }).textContent).toContain('Mezcla 2 competiciones');
  fireEvent.change(select('Competición'), { target: { value: '2' } });
  await waitFor(async () =>
    expect(rowsOf(await table(`Indicadores de ${A}`))[1]).toEqual(['Partidos', '2', '1', '1']),
  );
  expect(router.state.location.search).toBe('?team=10&league=2');
  expect(screen.queryByRole('table', { name: `Por competición de ${A}` })).toBeNull();
  expect(api.to('/teams/10/metrics').every((url) => !url.searchParams.has('league_id'))).toBe(true);
});

test('a split without matches says so instead of zero', async () => {
  stub((url) =>
    url.pathname === '/api/v1/teams/10/metrics'
      ? { body: synthetic.teamMetrics(10, A, synthetic.series([[2, 0, 1]])) }
      : undefined);
  renderApp('/teams?team=10');
  const rows = rowsOf(await table(`Indicadores de ${A}`));
  expect(rows[1]).toEqual(['Partidos', '1', '1', '0']);
  expect(rows[5]).toEqual(['Puntos', '3', '3', 'Sin partidos']);
  expect(rows[6][3]).toBe('Sin partidosn = 0');
});

test('without finished matches nothing is computed', async () => {
  stub((url) =>
    url.pathname === '/api/v1/teams/10/metrics' ? { body: synthetic.teamMetrics(10, A, [], 2) } : undefined);
  renderApp('/teams?team=10');
  const section = await screen.findByRole('region', { name: A });
  await waitFor(() => expect(section.textContent).toContain('No hay partidos con métricas'));
  expect(screen.queryByRole('table', { name: `Indicadores de ${A}` })).toBeNull();
  expect(screen.queryByRole('table', { name: `Partidos de ${A}` })).toBeNull();
});

test('the five-match average starts at the fifth match and the chart equals the table', async () => {
  stub();
  renderApp('/teams?team=10&vs=11');
  const rows = rowsOf(await table(`Partidos de ${A}`)).slice(1);
  expect(rows.map((row) => row[4])).toEqual([
    'Menos de 5', 'Menos de 5', 'Menos de 5', 'Menos de 5', '2,00', '1,60', '2,00',
  ]);
  expect(rows[0]).toEqual(
    ['1', 'Rival Inventado 1', '2 – 0', '3', 'Menos de 5', 'Local', '01/09/2024, 15:00', 'Liga Sintética'],
  );
  const link = within(await table(`Partidos de ${A}`)).getByRole('link', { name: 'Rival Inventado 2' });
  expect(link.getAttribute('href')).toBe('/fixtures/101');
  expect(screen.getByText(/Promedio de puntos en los últimos 5 partidos/)).toBeTruthy();
  await waitFor(() => expect(drawn.options.at(-1)?.series).toHaveLength(2));
  const option = drawn.options.at(-1);
  expect(option.xAxis.data).toEqual(['1', '2', '3', '4', '5', '6', '7']);
  expect(option.series.map((line: any) => line.name)).toEqual([A, B]);
  expect(option.series[0].data).toEqual([null, null, null, null, 2, 1.6, 2]);
  expect(option.series[1].data).toEqual([null, null, null]);
  // Told apart by more than colour, with units and a legend.
  expect(option.series[0].lineStyle.type).not.toBe(option.series[1].lineStyle.type);
  expect(option.series[0].symbol).not.toBe(option.series[1].symbol);
  expect(option.yAxis.name).toBe('Puntos por partido');
  expect(option.legend).toBeTruthy();
  expect(option.animation).toBe(true);
});

test('reduced motion draws without animation', async () => {
  vi.stubGlobal('matchMedia', (query: string) => ({ matches: query.includes('reduced-motion') }));
  stub();
  renderApp('/teams?team=10');
  await waitFor(() => expect(drawn.options.length).toBeGreaterThan(0));
  expect(drawn.options.at(-1).animation).toBe(false);
});

test('the chart is drawn again with the colours of the new theme', async () => {
  stub();
  renderApp('/teams?team=10');
  await waitFor(() => expect(drawn.options.length).toBeGreaterThan(0));
  fireEvent.click(screen.getByRole('button', { name: 'Usar tema claro' }));
  await waitFor(() => expect(drawn.themes.at(-1)).toBe('light'));
  expect(drawn.disposed).toBeGreaterThan(0);
});

test('a chart library that fails leaves the table usable', async () => {
  drawn.broken = true;
  stub();
  renderApp('/teams?team=10');
  expect(await screen.findByText(/No se pudo dibujar el gráfico/)).toBeTruthy();
  expect(rowsOf(await table(`Partidos de ${A}`))).toHaveLength(8);
});

test('a comparison warns about different competitions and match counts', async () => {
  stub();
  renderApp('/teams?team=10&vs=11&season=all');
  await table(`Indicadores de ${B}`);
  await table(`Indicadores de ${A}`);
  const text = warnings()?.textContent;
  expect(text).toContain(`Competiciones distintas: ${A} en Copa Sintética, Liga Sintética; ${B} en Liga Sintética.`);
  expect(text).toContain(`Número de partidos distinto: ${A} 7, ${B} 3.`);
  expect(text).not.toContain('Temporadas distintas');
});

test('a comparison warns about different seasons only when they differ', async () => {
  const same = synthetic.series([[1, 0, 1]]);
  let other = synthetic.series([[0, 0, 1]]);
  stub((url) => {
    if (url.pathname === '/api/v1/teams/10/metrics') return { body: synthetic.teamMetrics(10, A, same) };
    if (url.pathname === '/api/v1/teams/11/metrics') return { body: synthetic.teamMetrics(11, B, other) };
  });
  renderApp('/teams?team=10&vs=11');
  await table(`Indicadores de ${B}`);
  await table(`Indicadores de ${A}`);
  expect(warnings()).toBeNull();
  other = synthetic.series([[0, 0, 1]], '2023');
  fireEvent.change(select('Temporada'), { target: { value: 'all' } });
  await waitFor(() => expect(warnings()?.textContent).toContain('Temporadas distintas'));
});

test('choosing teams and filters lives in the URL, with back and forward', async () => {
  const api = stub();
  const router = renderApp('/teams');
  await waitFor(() => expect(select('Equipo').options.length).toBe(3));
  fireEvent.change(select('Equipo'), { target: { value: '10' } });
  await table(`Indicadores de ${A}`);
  fireEvent.change(select('Comparar con (opcional)'), { target: { value: '11' } });
  await table(`Indicadores de ${B}`);
  expect(router.state.location.search).toBe('?team=10&vs=11');
  await router.navigate(-1);
  await waitFor(() => expect(screen.queryByRole('table', { name: `Indicadores de ${B}` })).toBeNull());
  expect(select('Comparar con (opcional)').value).toBe('');
  await router.navigate(1);
  await table(`Indicadores de ${B}`);
  fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '2024-08-01' } });
  fireEvent.click(screen.getByRole('button', { name: 'Aplicar fechas' }));
  await waitFor(() =>
    expect(api.to('/teams/11/metrics').at(-1)?.searchParams.get('from')).toBe('2024-08-01T05:00:00.000Z'),
  );
  expect(api.to('/teams/10/metrics').at(-1)?.searchParams.get('season')).toBe('2024');
});

test('the team search is debounced and keeps the chosen team selectable', async () => {
  const api = stub((url) =>
    url.pathname === '/api/v1/teams' && url.searchParams.has('search')
      ? { body: { ...synthetic.teamList, items: [], next_cursor: null } }
      : undefined);
  renderApp('/teams?team=10');
  await table(`Indicadores de ${A}`);
  const box = screen.getByRole('searchbox', { name: 'Buscar equipo' });
  for (const value of ['z', 'zz', 'zzz']) fireEvent.change(box, { target: { value } });
  expect(await screen.findByText('Ningún equipo coincide con la búsqueda.')).toBeTruthy();
  const asked = api.to('/teams').map((url) => url.searchParams.get('search')).filter(Boolean);
  expect(asked).toEqual(['zzz']);
  expect(select('Equipo').value).toBe('10');
});

test('a team that does not exist is said without retry, and bad ids ask nothing', async () => {
  const api = stub((url) =>
    url.pathname === '/api/v1/teams/999/metrics' ? failure(404, 'not_found') : undefined);
  renderApp('/teams?team=999&vs=abc');
  expect(await screen.findByText('No hay ningún equipo con esta dirección.')).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Reintentar' })).toBeNull();
  expect(api.calls.filter((url) => url.pathname.endsWith('/metrics'))).toHaveLength(1);
});

test('a team without matches under the filters is said plainly, without comparing', async () => {
  stub((url) =>
    url.pathname === '/api/v1/teams/11/metrics' ? { body: synthetic.teamMetrics(11, B, []) } : undefined);
  renderApp('/teams?team=10&vs=11');
  await table(`Indicadores de ${A}`);
  await waitFor(() => expect(warnings()?.textContent).toBe(`${B} no tiene partidos con estos filtros.`));
});

test('the chart follows its box, not only the window, and lets go of it', async () => {
  const observers: { changed: () => void; watched: Element[]; live: boolean }[] = [];
  vi.stubGlobal(
    'ResizeObserver',
    class {
      found = { changed: () => {}, watched: [] as Element[], live: true };
      constructor(changed: () => void) {
        this.found.changed = changed;
        observers.push(this.found);
      }
      observe(element: Element) {
        this.found.watched.push(element);
      }
      disconnect() {
        this.found.live = false;
      }
    },
  );
  stub();
  const router = renderApp('/teams?team=10');
  await waitFor(() => expect(observers.filter((found) => found.live)).toHaveLength(1));
  const [observer] = observers.filter((found) => found.live);
  expect(observer.watched[0].className).toBe('chart');
  observer.changed();
  expect(drawn.resized).toBe(1);
  await router.navigate('/dashboard');
  await waitFor(() => expect(observers.every((found) => !found.live)).toBe(true));
});

test('a team is not offered to be compared with itself', async () => {
  stub();
  renderApp('/teams?team=10');
  await table(`Indicadores de ${A}`);
  await waitFor(() => expect(select('Equipo').options.length).toBe(3));
  const offered = [...select('Comparar con (opcional)').options].map((option) => option.value);
  expect(offered).toEqual(['', '11']);
  expect([...select('Equipo').options].map((option) => option.value)).toEqual(['', '10', '11']);
});

test('an address with the same team twice shows it once and says why', async () => {
  const api = stub();
  const router = renderApp('/teams?team=10&vs=10');
  await table(`Indicadores de ${A}`);
  expect(screen.getByText(/La dirección pide el mismo equipo dos veces/)).toBeTruthy();
  expect(screen.getAllByRole('table', { name: `Indicadores de ${A}` })).toHaveLength(1);
  expect(screen.getAllByRole('table', { name: `Partidos de ${A}` })).toHaveLength(1);
  expect(select('Comparar con (opcional)').value).toBe('');
  await waitFor(() => expect(drawn.options.at(-1)?.series).toHaveLength(1));
  expect(api.to('/teams/10/metrics')).toHaveLength(1);
  fireEvent.change(select('Comparar con (opcional)'), { target: { value: '11' } });
  await table(`Indicadores de ${B}`);
  expect(router.state.location.search).toBe('?team=10&vs=11');
});

test('no image and no external address reaches the page', async () => {
  stub();
  renderApp('/teams?team=10&vs=11');
  await table(`Partidos de ${B}`);
  expect(document.querySelectorAll('img, picture, image, iframe, [src], [srcset]')).toHaveLength(0);
  expect(document.body.innerHTML).not.toMatch(/https?:\/\/|url\(/);
});

test('the current squad of each team, without inventing what is unknown', async () => {
  stub();
  renderApp('/teams?team=10&vs=11');
  const table = await screen.findByRole('table', { name: `Plantilla actual de ${A}` });
  const rows = within(table).getAllByRole('row').map((row) => [...row.children].map((c) => c.textContent));
  expect(rows).toEqual([
    ['Jugador', 'Posición', 'Dorsal', 'Última planilla', 'Partidos con estadísticas', 'Minutos'],
    ['Jugador Sintético', 'Portero', '1', '11/01/2025', '3', '270'],
    ['Suplente Sintético', 'Sin dato', 'Sin dato', '11/01/2025', '0', 'Sin dato'],
  ]);
  expect(within(table).getByRole('link', { name: 'Jugador Sintético' }).getAttribute('href')).toBe(
    '/players?player=100',
  );
  const section = screen.getByRole('region', { name: `Plantilla actual de ${A}` });
  expect(section.textContent).toContain('Temporada 2025/26');
  expect(section.textContent).toContain('quien no ha sido convocado no aparece');
  expect(section.textContent).toContain('Fuente: API-Football');
  const other = await screen.findByRole('region', { name: 'Plantilla actual de Club Sintético B' });
  expect(other.textContent).toContain('Sin planillas de esta temporada');
  expect(within(other).queryByRole('table')).toBeNull();
});

test('the squad has its own loading, error and stale states', async () => {
  let down = true;
  stub((url) => {
    if (url.pathname !== '/api/v1/teams/10/squad') return;
    if (down) return failure(400, 'broken', 'req-s-1');
    return {
      body: { ...synthetic.squad, freshness: { status: 'stale', observed_at: null } },
    };
  });
  renderApp('/teams?team=10');
  expect(screen.queryByRole('table', { name: `Plantilla actual de ${A}` })).toBeNull();
  const alert = await screen.findByRole('alert');
  expect(alert.textContent).toContain('req-s-1');
  down = false;
  fireEvent.click(within(alert).getByRole('button', { name: 'Reintentar' }));
  const section = await screen.findByRole('region', { name: `Plantilla actual de ${A}` });
  expect(within(section).getByRole('status', { name: 'Datos desactualizados' })).toBeTruthy();
});
