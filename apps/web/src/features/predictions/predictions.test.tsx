import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { createQueryClient } from '../../lib/query';
import { failure, renderApp, stubApi, type Handler } from '../../test/api';
import * as matchPayloads from '../../test/match';
import {
  cardPerformance,
  performance,
  upcomingCollection,
  upcomingMatch,
  upcomingPrediction,
} from '../../test/upcoming';

const UPCOMING = '/api/v1/predictions/upcoming';
const PERFORMANCE = '/api/v1/predictions/performance';
const CARD_PERFORMANCE = '/api/v1/predictions/cards/performance';

const stub = (handler: Handler = () => undefined) =>
  stubApi((url) => {
    const own = handler(url);
    if (own) return own;
    if (url.pathname === UPCOMING) return { body: upcomingCollection([upcomingMatch(1)]) };
    if (url.pathname === PERFORMANCE) return { body: performance() };
    if (url.pathname === CARD_PERFORMANCE) return { body: cardPerformance() };
    return undefined;
  });
const listing = (...items: Parameters<typeof upcomingCollection>) =>
  stub((url) => (url.pathname === UPCOMING ? { body: upcomingCollection(...items) } : undefined));
const card = (id = 1) =>
  screen.findByRole('article', { name: `Local Sintético ${id} contra Visita Sintética ${id}` });
const page = () => screen.findByRole('heading', { level: 1, name: 'Predicciones' });

test('a match shows Bogota time, competition, probabilities, goals and scores', async () => {
  stub();
  renderApp('/predictions');
  const found = await card();
  expect(screen.getByRole('heading', { level: 2, name: 'Viernes, 2 de enero de 2099' })).toBeTruthy();
  expect(found.textContent).toContain('15:00');
  expect(found.textContent).toContain('Liga Sintética');
  const list = within(found).getByRole('list', { name: /^Probabilidades a 90 minutos/ });
  expect(within(list).getAllByRole('listitem').map((item) => item.textContent)).toEqual([
    'Gana Local Sintético 151,2 %',
    'Empate26,3 %',
    'Gana Visita Sintética 122,5 %',
  ]);
  expect(found.textContent).toContain('Local Sintético 1 1,57 · Visita Sintética 1 0,93');
  expect(found.textContent).toContain('1 – 0 (13,1 %)');
  expect(found.textContent).toContain('2 – 0 (10,4 %)');
  expect(found.textContent).toContain('45,6 %');
  expect(within(found).getByRole('link').getAttribute('href')).toBe('/fixtures/1');
  expect(found.textContent).not.toMatch(/Sin favorito claro|no coinciden/);
});

test('the page says where each number comes from and how far to trust it', async () => {
  stub();
  renderApp('/predictions');
  const found = await card();
  expect(found.textContent).toContain('Ganador: M1 · Elo');
  expect(found.textContent).toContain('Goles y marcadores: M3 · Dixon-Coles');
  expect(found.textContent).toContain('Calculada el 28/12/2098, 12:00');
  expect(found.textContent).toContain('Último resultado usado: partido del 27/12/2098, 14:00');
  const main = screen.getByRole('main').textContent!;
  expect(main).toContain('el favorito gana cerca de la mitad de las veces');
  expect(main).toContain('El ganador y los goles no usan lesiones ni alineaciones');
  expect(main).not.toMatch(/apuesta|cuota|apost/i);
});

test('doubts are written next to the match', async () => {
  const warnings = ['stale_results', 'low_history', 'algo_nuevo'];
  listing([
    upcomingMatch(1, {
      prediction: upcomingPrediction({ clear_favourite: false, models_agree: false, warnings }),
    }),
  ]);
  renderApp('/predictions');
  const text = (await card()).textContent!;
  expect(text).toContain('Sin favorito claro');
  expect(text).toContain('Los modelos no coinciden');
  expect(text).toContain('Faltan resultados recientes de esta competición');
  expect(text).toContain('menos de 20 partidos guardados');
  expect(text).toContain('Aviso del cálculo sin descripción (algo_nuevo)');
});

test('a prediction without a goals model says so instead of showing zeros', async () => {
  const prediction = upcomingPrediction({ goals_model: null, models_agree: null });
  listing([upcomingMatch(1, { prediction })]);
  renderApp('/predictions');
  const text = (await card()).textContent!;
  expect(text).toContain('Sin goles ni marcadores estimados');
  expect(text).not.toMatch(/no coinciden|0,00/);
});

test.each([
  ['competition_not_modelled', 'Esta competición no tiene modelo'],
  ['not_computed', 'Todavía no se ha calculado'],
  ['kickoff_changed', 'La fecha del partido cambió'],
  ['algo_nuevo', 'Sin predicción (algo_nuevo).'],
])('a match without prediction for %s explains it', async (reason, text) => {
  listing([upcomingMatch(1, { prediction: null, unavailable_reason: reason })]);
  renderApp('/predictions');
  const found = await card();
  expect(found.textContent).toContain(text);
  expect(within(found).queryByRole('list')).toBeNull();
});

test('nothing computed at all is said once for the page', async () => {
  listing([
    upcomingMatch(1, { prediction: null, unavailable_reason: 'not_computed' }),
    upcomingMatch(2, { prediction: null, unavailable_reason: 'competition_not_modelled' }),
  ]);
  renderApp('/predictions');
  await card();
  expect(screen.getByText(/^Todavía no se han calculado las predicciones de estos partidos/)).toBeTruthy();
});

test('a match that has already started no longer looks upcoming', async () => {
  listing([upcomingMatch(1, { kickoff_at: '2020-01-01T20:00:00Z' })]);
  renderApp('/predictions');
  const found = await card();
  expect(found.textContent).toContain('Este partido ya empezó');
  expect(found.textContent).toContain('se calculó antes del inicio');
});

test('an open page notices the kick-off without reading again', async () => {
  const kickoff_at = new Date(Date.now() + 1500).toISOString();
  listing([upcomingMatch(1, { kickoff_at })]);
  renderApp('/predictions');
  const found = await card();
  expect(found.textContent).not.toContain('Este partido ya empezó');
  await waitFor(() => expect(found.textContent).toContain('Este partido ya empezó'), {
    timeout: 5000,
  });
});

test('reading again drops a match that has started', async () => {
  let started = false;
  stub((url) => {
    if (url.pathname !== UPCOMING) return undefined;
    const items = started ? [upcomingMatch(2)] : [upcomingMatch(1), upcomingMatch(2)];
    return { body: upcomingCollection(items) };
  });
  const client = createQueryClient({ retryDelay: 0 });
  renderApp('/predictions', client);
  await card(1);
  started = true;
  await client.refetchQueries({ queryKey: ['upcoming'] });
  await waitFor(() => expect(screen.getAllByRole('article')).toHaveLength(1));
});

test('every page is read', async () => {
  const api = stub((url) => {
    if (url.pathname !== UPCOMING) return undefined;
    return url.searchParams.get('cursor')
      ? { body: upcomingCollection([upcomingMatch(2)]) }
      : { body: upcomingCollection([upcomingMatch(1)], 'sigue') };
  });
  renderApp('/predictions');
  await card(2);
  await card(1);
  expect(api.to('/predictions/upcoming')).toHaveLength(2);
});

test('the league filter lives in the address', async () => {
  const api = stub();
  const router = renderApp('/predictions?league=1');
  await card();
  expect(api.to('/predictions/upcoming')[0].searchParams.get('league')).toBe('1');
  const select = screen.getByRole('combobox', { name: 'Competición' }) as HTMLSelectElement;
  expect(select.value).toBe('1');
  fireEvent.change(select, { target: { value: '' } });
  await waitFor(() => expect(router.state.location.search).toBe(''));
  await waitFor(() =>
    expect(api.to('/predictions/upcoming').at(-1)!.searchParams.has('league')).toBe(false),
  );
});

test('an empty week says so and stale data is flagged', async () => {
  listing([], null, 'stale');
  renderApp('/predictions');
  await page();
  expect(await screen.findByText(/^No hay partidos programados en los próximos 7 días/)).toBeTruthy();
  expect(screen.getByRole('status', { name: 'Datos desactualizados' })).toBeTruthy();
});

test('a failed list can be retried', async () => {
  let down = true;
  stub((url) =>
    url.pathname === UPCOMING && down ? failure(503, 'database_unavailable') : undefined,
  );
  renderApp('/predictions');
  const alert = await screen.findByRole('alert');
  expect(alert.textContent).toContain('database_unavailable');
  down = false;
  fireEvent.click(within(alert).getByRole('button', { name: 'Reintentar' }));
  await card();
});

const scored = (matches: number) =>
  stub((url) => (url.pathname === PERFORMANCE ? { body: performance(matches) } : undefined));
const how = () => screen.findByRole('region', { name: 'Cómo va' });

test('performance compares each model with the league frequencies', async () => {
  scored(140);
  renderApp('/predictions');
  const region = await how();
  const table = await within(region).findByRole('table', { name: /predicciones/ });
  const rows = within(table)
    .getAllByRole('row')
    .map((row) => [...row.children].map((cell) => cell.textContent));
  expect(rows).toEqual([
    ['Referencia', 'Aciertos del favorito', 'LogLoss', 'Brier'],
    ['M1 · Elo (ganador)', '70 de 140 (50,0 %)', '0,988', '0,587'],
    ['M3 · Dixon-Coles (goles)', '69 de 140 (49,3 %)', '0,990', '0,589'],
    ['Frecuencias de la liga (sin modelo)', '60 de 140 (42,9 %)', '1,079', '0,652'],
  ]);
  expect(region.textContent).toContain('Partidos medidos: 140');
  expect(region.textContent).toContain('cuanto más bajo, mejor');
  expect(region.textContent).not.toContain('Todavía son pocos');
});

test('with fewer than 100 matches it is too early to conclude', async () => {
  scored(12);
  renderApp('/predictions');
  const region = await how();
  await within(region).findByRole('table', { name: /predicciones/ });
  expect(region.textContent).toContain('Todavía son pocos partidos para concluir');
});

test('with no measured match there are no figures', async () => {
  scored(0);
  renderApp('/predictions');
  const region = await how();
  expect(await within(region).findByText(/^Todavía no hay partidos medidos/)).toBeTruthy();
  expect(within(region).queryByRole('table', { name: /predicciones/ })).toBeNull();
  expect(region.textContent).not.toMatch(/0,000|0 de 0/);
});

const matchStub = (extra: object) =>
  stubApi((url) =>
    url.pathname === '/api/v1/fixtures/5/predictions'
      ? { body: { fixture_id: 5, prediction: null, unavailable_reason: 'not_published', ...extra } }
      : matchPayloads.matchReplies(url),
  );

test('the match page shows the same upcoming prediction', async () => {
  matchStub({ upcoming: upcomingPrediction({ clear_favourite: false }) });
  renderApp('/fixtures/5');
  const section = await screen.findByRole('region', { name: 'Predicción' });
  const list = await within(section).findByRole('list', { name: /^Probabilidades a 90 minutos/ });
  expect(list.textContent).toContain('51,2 %');
  expect(section.textContent).toContain('Sin favorito claro');
  expect(section.textContent).toContain('Ganador: M1 · Elo');
  expect(section.textContent).toContain('el favorito gana cerca de la mitad de las veces');
  // The invented match of the payload was played in 2024.
  expect(section.textContent).toContain('Este partido ya empezó');
  expect(section.textContent).not.toContain('Evaluación retrospectiva');
  expect(screen.queryByRole('region', { name: 'Matriz de marcadores' })).toBeNull();
});

test('a match without it keeps its reason', async () => {
  matchStub({});
  renderApp('/fixtures/5');
  const section = await screen.findByRole('region', { name: 'Predicción' });
  expect(await within(section).findByText('No hay predicción publicada para este partido.')).toBeTruthy();
});

test('the match opened from the list links back to it', async () => {
  stub((url) => (url.pathname.startsWith('/api/v1/fixtures/') ? matchPayloads.matchReplies(url) : undefined));
  const router = renderApp('/predictions?league=1');
  fireEvent.click(within(await card()).getByRole('link'));
  fireEvent.click(await screen.findByRole('link', { name: 'Volver a las predicciones' }));
  await page();
  expect(router.state.location.search).toBe('?league=1');
});
