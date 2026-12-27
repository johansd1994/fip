import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { createQueryClient } from '../../lib/query';
import { failure, fixtures, match, renderApp, stubApi, type Handler } from '../../test/api';
import * as synthetic from '../../test/match';

const stub = (handler: Handler = () => undefined) =>
  stubApi((url) => handler(url) ?? synthetic.matchReplies(url));
const region = (name: string) => screen.findByRole('region', { name });
const only = (path: string, body: unknown) => (url: URL) =>
  url.pathname === `/api/v1/fixtures/5${path}` ? { body } : undefined;
const rowsOf = (table: HTMLElement) =>
  within(table).getAllByRole('row').map((row) => [...row.children].map((cell) => cell.textContent));
const HOME = 'Local Sintético';
const AWAY = 'Visita Sintética';

test('the header shows competition, round, Bogota time, status and the 90-minute score', async () => {
  stub();
  renderApp('/fixtures/5');
  expect(await screen.findByRole('heading', { level: 1, name: `${HOME} contra ${AWAY}` })).toBeTruthy();
  const header = await region('Resultado');
  expect(header.textContent).toContain('Liga Sintética · Temporada 2024/25 · Jornada 3');
  expect(header.textContent).toContain('17/08/2024, 20:30');
  expect(header.textContent).toContain('hora de Bogotá');
  expect(header.textContent).toContain('Finalizado');
  expect(header.textContent).toContain('A los 90 minutos2 – 1');
  expect(header.textContent).not.toMatch(/prórroga|Penales/i);
  expect(header.textContent).toContain('Fuente: API-Football · Datos al 15/01/2025, 07:00');
  await waitFor(() => expect(document.title).toBe(`${HOME} contra ${AWAY} · FIP`));
});

test('extra time and penalties are labelled apart from the 90-minute score', async () => {
  stub(only('', synthetic.detail({
    status: 'PEN',
    score: { home: 0, away: 1 },
    extra_time: { home: 2, away: 1 },
    penalties: { home: 5, away: 6 },
  })));
  renderApp('/fixtures/5');
  const header = await region('Resultado');
  expect(header.textContent).toContain('A los 90 minutos0 – 1');
  expect(header.textContent).toContain('Goles en la prórroga2 – 1');
  expect(header.textContent).toContain('Tras la prórroga2 – 2');
  expect(header.textContent).toContain('Tanda de penales5 – 6');
});

test.each(['1H', 'HT', '2H', 'SUSP', 'ABD', 'NS'])(
  'the score of a match with status %s is provisional and is not compared',
  async (status) => {
    stub(only('', synthetic.detail({ status, score: { home: 1, away: 0 } })));
    renderApp('/fixtures/5');
    const header = await region('Resultado');
    expect(header.textContent).toContain('Marcador provisional1 – 0');
    expect(header.textContent).not.toContain('A los 90 minutos');
    const section = await region('Predicción');
    await waitFor(() => expect(section.textContent).toContain('Sin resultado a 90 minutos'));
    expect(section.textContent).not.toContain('Resultado real');
    expect((await region('Matriz de marcadores')).textContent).not.toContain('★');
  },
);

test.each(['AWD', 'WO'])(
  'a score with status %s is an awarded result, not a 90-minute one',
  async (status) => {
    stub(only('', synthetic.detail({ status, score: { home: 3, away: 0 } })));
    renderApp('/fixtures/5');
    const header = await region('Resultado');
    expect(header.textContent).toContain('Resultado adjudicado, no jugado a 90 minutos3 – 0');
    expect(header.textContent).not.toContain('provisional');
    expect(header.textContent).not.toContain('A los 90 minutos');
    const section = await region('Predicción');
    await waitFor(() => expect(section.textContent).toContain('Sin resultado a 90 minutos'));
    expect(section.textContent).not.toContain('Resultado real');
    expect((await region('Matriz de marcadores')).textContent).not.toContain('★');
  },
);

test('extra time still being played is not a result after extra time', async () => {
  stub(only('', synthetic.detail({ status: 'ET', score: { home: 1, away: 1 }, extra_time: { home: 1, away: 0 } })));
  renderApp('/fixtures/5');
  const header = await region('Resultado');
  expect(header.textContent).toContain('Marcador provisional1 – 1');
  expect(header.textContent).not.toContain('Tras la prórroga');
});

test('a three-way tie is not told as two results', async () => {
  const probabilities = { home: 1 / 3, draw: 1 / 3, away: 1 / 3 };
  stub((url) =>
    url.pathname.endsWith('/predictions') && !url.search
      ? { body: { fixture_id: 5, prediction: { ...synthetic.prediction, probabilities }, unavailable_reason: null } }
      : undefined);
  renderApp('/fixtures/5');
  await waitFor(async () =>
    expect((await region('Predicción')).textContent).toContain('Los tres resultados comparten la probabilidad más alta'),
  );
  expect((await region('Predicción')).textContent).not.toContain('Dos resultados');
});

test('the goal model can be on a later page of the models', async () => {
  const api = stub((url) => {
    if (url.pathname !== '/api/v1/models') return;
    const second = url.searchParams.get('cursor') === 'more';
    const items = synthetic.models.items.filter((model) => (model.id === 'm3-synthetic') === second);
    return { body: { ...synthetic.models, items, next_cursor: second ? null : 'more' } };
  });
  renderApp('/fixtures/5');
  await screen.findByRole('table', { name: 'Probabilidad de cada marcador (%), modelo M3 · Dixon-Coles' });
  expect(api.to('/models').map((url) => url.searchParams.get('cursor'))).toEqual([null, 'more']);
});

test('teams and players lead to their own screens', async () => {
  stub();
  renderApp('/fixtures/5');
  const header = await region('Resultado');
  expect(within(header).getByRole('link', { name: HOME }).getAttribute('href')).toBe('/teams?team=10&season=2024');
  const injuries = await region('Lesiones y dudas');
  const link = await within(injuries).findByRole('link', { name: 'Jugador Inventado Dos' });
  expect(link.getAttribute('href')).toBe('/players?player=2');
  const events = await region('Eventos');
  const incoming = await within(events).findByRole('link', { name: 'Jugador Inventado Cuatro' });
  expect(incoming.getAttribute('href')).toBe('/players?player=4');
});

test('a match without a stored revision says so and invents no score', async () => {
  stub(only('', { ...synthetic.detail(), revision: null, unavailable_reason: 'no_revision' }));
  renderApp('/fixtures/5');
  const header = await region('Resultado');
  expect(header.textContent).toContain('No hay datos guardados del partido');
  expect(header.textContent).not.toContain('0 – 0');
});

test('probabilities equal the payload, labelled as retrospective, beside the result', async () => {
  stub();
  renderApp('/fixtures/5');
  const section = await region('Predicción');
  const list = await within(section).findByRole('list', { name: 'Probabilidades a 90 minutos' });
  expect(within(list).getAllByRole('listitem').map((item) => item.textContent)).toEqual([
    `Gana ${HOME}25,1 %`,
    'Empate20,0 %',
    `Gana ${AWAY}54,9 %`,
  ]);
  await waitFor(() => expect(section.textContent).toContain('API-Football'));
  const text = section.textContent;
  expect(text).toContain('Evaluación retrospectiva');
  expect(text).toContain('no se publicaron antes del partido');
  expect(text).toContain(`La probabilidad más alta fue «Gana ${AWAY}» (54,9 %) y no ocurrió`);
  expect(text).toContain(`Resultado real a los 90 minutos: ${HOME} 2 – 1 ${AWAY}`);
  expect(text).toContain('Un solo partido no permite juzgar el modelo');
  for (const found of [
    'M1 · Elo', 'm1-synthetic', 'Modelo campeón', 'Prueba (test)', 'sin calibrar', 'pre_match',
    'pre_match-synthetic', '17/08/2024, 19:30', '01/03/2025, 07:00', 'test-2024-08',
    'a'.repeat(64), 'b'.repeat(64), 'reajuste mensual', 'se imputaron', 'API-Football',
  ]) expect(text).toContain(found);
});

test.each([
  [{ home: 2, away: 1 }, { home: 0.6, draw: 0.3, away: 0.1 }, /«Gana Local Sintético» \(60,0 %\) y ocurrió/],
  [{ home: 1, away: 1 }, { home: 0.3, draw: 0.5, away: 0.2 }, /«Empate» \(50,0 %\) y ocurrió/],
  [{ home: 0, away: 1 }, { home: 0.6, draw: 0.3, away: 0.1 }, /y no ocurrió/],
  [{ home: 1, away: 1 }, { home: 0.4, draw: 0.2, away: 0.4 }, /Dos resultados comparten la probabilidad más alta/],
])('compares the highest probability with the result %o', async (score, probabilities, expected) => {
  stub((url) => {
    if (url.pathname === '/api/v1/fixtures/5') return { body: synthetic.detail({ score }) };
    if (url.pathname.endsWith('/predictions') && !url.search) {
      return { body: { fixture_id: 5, prediction: { ...synthetic.prediction, probabilities }, unavailable_reason: null } };
    }
  });
  renderApp('/fixtures/5');
  await waitFor(async () => expect((await region('Predicción')).textContent).toMatch(expected));
});

test.each([
  ['competition_not_modelled', 'Esta competición no tiene modelo'],
  ['no_champion', 'No hay un modelo campeón'],
  ['outside_published_period', 'El partido está fuera del periodo con predicciones publicadas'],
  ['not_published', 'No hay predicción publicada para este partido'],
  ['something_new', 'Sin predicción (something_new)'],
])('without prediction (%s) says why and asks for no matrix', async (reason, message) => {
  const api = stub((url) =>
    url.pathname.endsWith('/predictions') ? synthetic.noPrediction(reason) : undefined);
  renderApp('/fixtures/5');
  expect((await region('Predicción')).textContent).toBeTruthy();
  await waitFor(async () => expect((await region('Predicción')).textContent).toContain(message));
  expect(screen.queryByRole('list', { name: 'Probabilidades a 90 minutos' })).toBeNull();
  expect(screen.queryByRole('region', { name: 'Matriz de marcadores' })).toBeNull();
  expect(api.to('/models')).toEqual([]);
});

test('the matrix comes from the goal model with the best validation LogLoss and says which', async () => {
  const api = stub();
  renderApp('/fixtures/5');
  const table = await screen.findByRole('table', { name: 'Probabilidad de cada marcador (%), modelo M3 · Dixon-Coles' });
  const section = await region('Matriz de marcadores');
  expect(api.to('/fixtures/5/predictions').map((url) => url.searchParams.get('model_version')))
    .toEqual([null, 'm3-synthetic']);
  expect(section.textContent).toContain('m3-synthetic');
  expect(section.textContent).toContain('no del campeón M1 · Elo');
  expect(section.textContent).toContain(`Filas: goles de ${HOME}`);
  expect(section.textContent).toContain(`Columnas: goles de ${AWAY}`);
  expect(section.textContent).toContain('Fuera de la cuadrícula: 26,0 %');
  expect(section.textContent).toContain(`Goles esperados: ${HOME} 1,35 · ${AWAY} 0,92`);
  expect(rowsOf(table).slice(1)).toEqual([
    ['0', '10,0', '5,0', '3,0'],
    ['1', '20,0', '15,0', '7,0'],
    ['2', '12,0', '<0,1★ marcador real', '2,0'],
  ]);
});

test('a real score beyond the grid is stated, not marked', async () => {
  stub(only('', synthetic.detail({ score: { home: 4, away: 0 } })));
  renderApp('/fixtures/5');
  const section = await region('Matriz de marcadores');
  await within(section).findByRole('table');
  expect(section.textContent).toContain('El marcador real 4 – 0 queda fuera de la cuadrícula');
  expect(section.textContent).not.toContain('★');
});

test('injuries, events and statistics equal the payload', async () => {
  stub();
  renderApp('/fixtures/5');
  const injuries = await region('Lesiones y dudas');
  await within(injuries).findByRole('table');
  expect(rowsOf(within(injuries).getByRole('table')).slice(1)).toEqual([
    [HOME, 'Jugador Inventado Uno', 'Baja', 'Synthetic reason'],
    [AWAY, 'Jugador Inventado Dos', 'En duda', 'Other reason'],
  ]);
  expect(injuries.textContent).toContain('Es lo que el proveedor informa hoy');
  expect(injuries.textContent).toContain('no se sabe si se conocía antes del partido');

  const events = await region('Eventos');
  await within(events).findByRole('table');
  expect(rowsOf(within(events).getByRole('table')).slice(1)).toEqual([
    ['10′', HOME, 'Gol', 'Jugador Inventado UnoAsistencia: Jugador Inventado Tres'],
    ['45+2′', AWAY, 'Cambio 1', 'Entra: Jugador Inventado CuatroSale: Jugador Inventado Uno'],
  ]);

  const statistics = await region('Estadísticas');
  await within(statistics).findByRole('table');
  // A recorded zero is a zero; a missing value and a missing row are not.
  expect(rowsOf(within(statistics).getByRole('table'))).toEqual([
    ['Estadística', HOME, AWAY],
    ['Posesión', '58 %', '42 %'],
    ['Goles esperados (xG)', '1,80', '0,40'],
    ['Tiros totales', '12', 'Sin dato'],
    ['Tarjetas rojas', '0', 'Sin dato'],
  ]);
  expect(statistics.textContent).toContain(`Con dato: ${HOME} en 4 de 4 estadísticas; ${AWAY} en 2 de 4.`);
  for (const section of [injuries, events, statistics]) {
    expect(section.textContent).toContain('Fuente: API-Football · Datos al 15/01/2025, 07:00');
  }
});

test('reads every page of events', async () => {
  const api = stub((url) => {
    if (!url.pathname.endsWith('/events') || url.searchParams.has('cursor')) return;
    return { body: { ...synthetic.events, next_cursor: 'more' } };
  });
  renderApp('/fixtures/5');
  const events = await region('Eventos');
  await waitFor(() => expect(within(events).getAllByRole('row')).toHaveLength(5));
  expect(api.to('/fixtures/5/events').map((url) => url.searchParams.get('cursor'))).toEqual([null, 'more']);
});

test.each([
  ['injuries', 'Lesiones y dudas', 'not_collected', 'No recopilado'],
  ['injuries', 'Lesiones y dudas', 'empty', 'no significa que no hubiera lesionados'],
  ['events', 'Eventos', 'not_collected', 'No recopilado'],
  ['events', 'Eventos', 'empty', 'Recopilado, sin eventos'],
  ['statistics', 'Estadísticas', 'not_collected', 'No recopilado'],
  ['statistics', 'Estadísticas', 'empty', 'Recopilado, sin estadísticas'],
])('%s: %s is told apart', async (path, name, availability, message) => {
  const items = availability === 'empty' ? [] : null;
  stub(only(`/${path}`, { ...synthetic.events, availability, items }));
  renderApp('/fixtures/5');
  await waitFor(async () => expect((await region(name)).textContent).toContain(message));
  const section = await region(name);
  expect(within(section).queryByRole('table')).toBeNull();
  if (availability === 'empty') expect(section.textContent).not.toContain('No recopilado');
});

test.each([
  ['/fixtures/5/predictions', 'Predicción'],
  ['/fixtures/5/injuries', 'Lesiones y dudas'],
  ['/fixtures/5/events', 'Eventos'],
  ['/fixtures/5/statistics', 'Estadísticas'],
  ['/models', 'Matriz de marcadores'],
])('%s failing leaves the other sections and can be retried', async (path, name) => {
  let down = true;
  stub((url) =>
    down && url.pathname === `/api/v1${path}` ? failure(404, 'not_found', 'req-part-3') : undefined);
  renderApp('/fixtures/5');
  const section = await region(name);
  const alert = await within(section).findByRole('alert');
  expect(alert.textContent).toContain('req-part-3');
  await waitFor(() => expect(screen.getAllByRole('table').length).toBeGreaterThanOrEqual(2));
  expect(screen.getAllByRole('alert')).toHaveLength(1);
  down = false;
  fireEvent.click(within(alert).getByRole('button', { name: 'Reintentar' }));
  await within(section).findAllByRole(name === 'Predicción' ? 'list' : 'table');
  expect(screen.queryByRole('alert')).toBeNull();
});

test('a failed refetch keeps the match on screen', async () => {
  let down = false;
  stub((url) => (down && url.pathname === '/api/v1/fixtures/5' ? failure(404, 'not_found') : undefined));
  const client = createQueryClient({ retryDelay: 0 });
  renderApp('/fixtures/5', client);
  await region('Resultado');
  down = true;
  await client.refetchQueries({ queryKey: ['fixture'] });
  expect((await screen.findByRole('alert')).textContent).toContain('se muestra la respuesta anterior');
  expect(screen.getByRole('region', { name: 'Resultado' }).textContent).toContain('2 – 1');
});

test('an unknown match has its own page with no retry', async () => {
  const api = stub((url) =>
    url.pathname === '/api/v1/fixtures/999' ? failure(404, 'not_found') : undefined);
  renderApp('/fixtures/999');
  expect(await screen.findByRole('heading', { level: 1, name: 'Partido no encontrado' })).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Reintentar' })).toBeNull();
  expect(screen.getByRole('link', { name: 'Volver a los partidos' })).toBeTruthy();
  expect(api.calls).toHaveLength(1);
});

test.each(['abc', '0', '1.5', '-3', '1e3', '99999999999999999999'])(
  'the id %s is not a match and nothing is asked',
  async (id) => {
    const api = stub();
    renderApp(`/fixtures/${id}`);
    expect(await screen.findByRole('heading', { level: 1, name: 'Partido no encontrado' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Reintentar' })).toBeNull();
    expect(api.calls).toEqual([]);
  },
);

test('the way back keeps the filters of the list', async () => {
  stubApi((url) =>
    url.pathname === '/api/v1/fixtures' ? { body: fixtures([match(5)]) } : synthetic.matchReplies(url));
  const router = renderApp('/dashboard?league=1&season=2023');
  fireEvent.click(await screen.findByRole('link', { name: /Local Sintético 5 2/ }));
  await waitFor(() => expect(router.state.location.pathname).toBe('/fixtures/5'));
  await region('Resultado');
  fireEvent.click(await screen.findByRole('link', { name: 'Volver a los partidos' }));
  await waitFor(() => expect(router.state.location.pathname).toBe('/dashboard'));
  expect(router.state.location.search).toBe('?league=1&season=2023');
});

test('no image and no external address reaches the page', async () => {
  const logo = 'https://images.example.invalid/logo.png';
  stub(only('', { ...synthetic.detail(), home: { id: 10, name: HOME, logo } }));
  renderApp('/fixtures/5');
  await screen.findAllByRole('table');
  await region('Estadísticas');
  expect(document.querySelectorAll('img, picture, image, iframe, [src], [srcset]')).toHaveLength(0);
  expect(document.body.innerHTML).not.toMatch(/https?:\/\/|url\(/);
});
