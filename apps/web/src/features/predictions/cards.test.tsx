import { fireEvent, screen, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { failure, renderApp, stubApi, type Handler } from '../../test/api';
import { matchReplies } from '../../test/match';
import {
  cardForecast,
  cardPerformance,
  performance,
  upcomingCollection,
  upcomingMatch,
  upcomingPrediction,
} from '../../test/upcoming';

const stub = (handler: Handler) =>
  stubApi((url) => {
    const own = handler(url);
    if (own) return own;
    if (url.pathname.endsWith('/cards/performance')) return { body: cardPerformance() };
    if (url.pathname.endsWith('/performance')) return { body: performance() };
    return matchReplies(url);
  });

const listing = (extra: Parameters<typeof upcomingMatch>[1]) => {
  stub((url) =>
    url.pathname === '/api/v1/predictions/upcoming'
      ? { body: upcomingCollection([upcomingMatch(1, extra)]) }
      : undefined,
  );
  renderApp('/predictions');
  return screen.findByRole('article');
};

const block = (inside: HTMLElement, level = 4) =>
  within(inside).getByRole('heading', { level, name: 'Tarjetas' }).parentElement!;

test('a match shows expected yellows against the league, the total and the reds', async () => {
  const text = block(await listing({ cards: cardForecast() })).textContent!;
  expect(text).toContain('Local Sintético 1: 1,84 (promedio de la liga: 1,91)');
  expect(text).toContain('Visita Sintética 1: 2,35 (promedio de la liga: 2,12)');
  expect(text).toContain('4,19 · 5 o más: 40,2 %');
  expect(text).toContain('Rojas: promedio de la liga, no un pronóstico de este partido');
  expect(text).toContain('Un equipo recibe roja en el 6,2 % de sus partidos.');
  expect(text).toContain('una segunda amarilla no se cuenta aparte');
  expect(text).toContain('Calculadas antes del inicio, el 28/12/2098, 12:00');
  expect(text).not.toMatch(/apuesta|cuota|apost/i);
});

test('the likely starters most at risk are folded, dated and linked', async () => {
  const found = block(await listing({ cards: cardForecast() }));
  const folded = within(found).getByText('Titulares probables con más riesgo').closest('details')!;
  expect(folded.open).toBe(false);
  expect(folded.textContent).toContain('si el jugador es titular');
  expect(folded.textContent).toContain('planilla del 27/12/2098');
  const home = within(folded).getByRole('list', { name: /Local Sintético 1/, hidden: true });
  const items = within(home).getAllByRole('listitem', { hidden: true });
  expect(items.map((item) => item.textContent)).toEqual([
    'Titular Inventado 1 31,0 %',
    'Titular Inventado 2 24,0 %',
    'Titular Inventado 3 20,0 %',
  ]);
  const [first] = within(home).getAllByRole('link', { hidden: true });
  expect(first.getAttribute('href')).toBe('/players?player=1');
});

test('a team without a sheet has no likely starters', async () => {
  const cards = cardForecast({ warnings: ['no_sheet'] });
  cards.away = { ...cards.away, sheet_date: null, players_at_risk: [] };
  const found = block(await listing({ cards }));
  expect(found.textContent).toContain('Visita Sintética 1: sin titulares probables.');
  expect(within(found).queryByRole('list', { name: /Visita/, hidden: true })).toBeNull();
});

test('card warnings name their block, with a fallback for new codes', async () => {
  const warnings = ['stale_sheets', 'no_sheet', 'low_history', 'ligue1_inconclusive', 'nuevo'];
  const text = block(await listing({ cards: cardForecast({ warnings }) })).textContent!;
  expect(text).toContain('Tarjetas: la última planilla de un equipo es anterior');
  expect(text).toContain('Tarjetas: un equipo no tiene planilla de liga');
  expect(text).toContain('Tarjetas: un equipo tiene menos de 20 partidos de liga');
  expect(text).toContain('Tarjetas: en la Ligue 1');
  expect(text).toContain('Aviso de tarjetas sin descripción (nuevo).');
});

test('a predicted match without cards says so in one line', async () => {
  const found = await listing({ cards: null });
  expect(found.textContent).toContain('Tarjetas sin calcular para este partido.');
  expect(within(found).queryByRole('heading', { name: 'Tarjetas' })).toBeNull();
});

test('a competition without a model says nothing about cards', async () => {
  const found = await listing({ prediction: null, unavailable_reason: 'competition_not_modelled' });
  expect(found.textContent).not.toMatch(/tarjetas/i);
});

test('cards show without a winner prediction', async () => {
  const found = await listing({
    prediction: null,
    unavailable_reason: 'kickoff_changed',
    cards: cardForecast(),
  });
  expect(found.textContent).toContain('La fecha del partido cambió');
  expect(block(found).textContent).toContain('4,19');
});

test.each([
  ['with', upcomingPrediction()],
  ['without', null],
])('after kickoff the start is said once, %s a winner prediction', async (_, prediction) => {
  const found = await listing({
    kickoff_at: '2020-01-01T20:00:00Z',
    prediction,
    unavailable_reason: prediction ? null : 'not_computed',
    cards: cardForecast(),
  });
  expect(found.textContent!.match(/Este partido ya empezó/g)).toHaveLength(1);
});

const match = (extra: object) => {
  stub((url) =>
    url.pathname === '/api/v1/fixtures/5/predictions'
      ? { body: { fixture_id: 5, prediction: null, unavailable_reason: 'not_published', ...extra } }
      : undefined,
  );
  renderApp('/fixtures/5');
  return screen.findByRole('region', { name: 'Predicción' });
};

test('the match page shows the whole block open, with or without a winner', async () => {
  const section = await match({ cards: cardForecast() });
  await within(section).findByRole('heading', { level: 3, name: 'Tarjetas' });
  const found = block(section, 3);
  expect(found.querySelector('details')).toBeNull();
  expect(within(found).getAllByRole('list')).toHaveLength(2);
  expect(section.textContent).toContain('No hay predicción publicada');
  // The invented match of the payload was played in 2024.
  expect(found.textContent).toContain('Este partido ya empezó');
});

test('the match page without cards says nothing about them', async () => {
  const section = await match({ upcoming: upcomingPrediction() });
  await within(section).findByRole('list', { name: /^Probabilidades/ });
  expect(within(section).queryByRole('heading', { name: 'Tarjetas' })).toBeNull();
});

const measured = (matches: number) => {
  stub((url) =>
    url.pathname.endsWith('/cards/performance') ? { body: cardPerformance(matches) } : undefined,
  );
  renderApp('/predictions');
  return screen.findByRole('region', { name: 'Cómo va' });
};

test('the measurement compares cards with the league', async () => {
  const region = await measured(140);
  const table = await within(region).findByRole('table', { name: /tarjetas/ });
  const rows = within(table)
    .getAllByRole('row')
    .map((row) => [...row.children].map((cell) => cell.textContent));
  expect(rows).toEqual([
    ['Medida', 'Pronóstico', 'Liga', 'Casos', 'Sin dato'],
    ['Amarillas por equipo (LogLoss)', '1,679', '1,696', '280', '3'],
    ['Amarilla del titular (Brier)', '0,134', '0,137', '2.380', '5'],
  ]);
  expect(region.textContent).toContain('Partidos medidos en tarjetas: 140');
  expect(region.textContent).not.toContain('pocos partidos');
});

test('few measured matches are flagged for cards', async () => {
  const region = await measured(12);
  await within(region).findByRole('table', { name: /tarjetas/ });
  expect(region.textContent).toContain('Tarjetas: todavía son pocos partidos para concluir');
});

test('with no measured match there are no card figures', async () => {
  const region = await measured(0);
  const empty = /^Todavía no hay partidos medidos en tarjetas/;
  expect(await within(region).findByText(empty)).toBeTruthy();
  expect(within(region).queryByRole('table', { name: /tarjetas/ })).toBeNull();
});

test('a failed card measurement keeps the other table and can be retried', async () => {
  let down = true;
  stub((url) =>
    url.pathname.endsWith('/cards/performance') && down
      ? failure(503, 'database_unavailable')
      : undefined,
  );
  renderApp('/predictions');
  const region = await screen.findByRole('region', { name: 'Cómo va' });
  const alert = await within(region).findByRole('alert');
  expect(await within(region).findByRole('table', { name: /predicciones/ })).toBeTruthy();
  down = false;
  fireEvent.click(within(alert).getByRole('button', { name: 'Reintentar' }));
  expect(await within(region).findByRole('table', { name: /tarjetas/ })).toBeTruthy();
});
