import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, expect, test, vi } from 'vitest';
import type { Schemas } from '../../lib/api';
import { createQueryClient } from '../../lib/query';
import { failure, renderApp, stubApi } from '../../test/api';
import { board, liveHistory, liveMatch, liveSeen, liveState, scheduled, worker } from '../../test/live';

// The channel has its own tests: here it never opens.
beforeEach(() => {
  vi.stubGlobal(
    'WebSocket',
    class {
      close() {}
    },
  );
});

const stub = (found: Schemas['LiveBoard']) =>
  stubApi((url) => (url.pathname === '/api/v1/live' ? { body: found } : undefined));
const open = (found = board()) => {
  const api = stub(found);
  renderApp('/live');
  return api;
};
const card = (id = 1) =>
  screen.findByRole('article', { name: `Local Sintético ${id} contra Visita Sintética ${id}` });
const status = () => screen.findByRole('region', { name: 'Estado del seguimiento' });

test('the status says how fresh the data is and what the worker does', async () => {
  open();
  const text = (await status()).textContent!;
  expect(text).toContain('Activo');
  expect(text).toContain('Última observación02/01/2098, 15:12');
  expect(text).toContain('Próxima consulta15:17');
  expect(text).toContain('12 de 50');
  expect(screen.queryByRole('note', { name: 'Datos sintéticos' })).toBeNull();
});

test.each([
  [null, 'Apagado: nunca se ha ejecutado'],
  [worker({ state: 'stopped', alive: false }), 'Apagado'],
  [worker({ alive: false }), 'Apagado: sin señales desde las 15:12'],
  [worker({ state: 'paused' }), 'En pausa'],
  [worker({ state: 'no_quota' }), 'Sin cuota'],
])('a worker that is %o is said in words', async (found, message) => {
  open(board([], { worker: found, stale: true }));
  const region = await status();
  expect(region.textContent).toContain(message);
  // Nothing is scheduled by a worker that is not there.
  if (!found?.alive) expect(region.textContent).toContain('Próxima consultaSin programar');
});

test('a blocked provider is said, and a replay is labelled', async () => {
  open(
    board([], {
      synthetic: true,
      quota: { used: 50, limit: 50, remaining: 0, blocked_until: '2098-01-02T21:00:00Z' },
    }),
  );
  expect((await status()).textContent).toContain('Bloqueada por el proveedor hasta las 16:00');
  expect(screen.getByRole('note', { name: 'Datos sintéticos' })).toBeTruthy();
});

test('a day without matches says so', async () => {
  open(board([], { as_of: null }));
  expect(await screen.findByText(/No hay partidos hoy/)).toBeTruthy();
  expect((await status()).textContent).toContain('Sin observaciones');
});

test('a match in play shows the observed minute, sendings-off and both predictions', async () => {
  open();
  const found = await card();
  expect(found.textContent).toContain('Segundo tiempo · min 57 · visto 15:12');
  const score = within(found).getByRole('list', { name: 'Marcador' });
  expect(within(score).getAllByRole('listitem').map((row) => row.textContent)).toEqual([
    'Local Sintético 1Sin expulsados1',
    'Visita Sintética 11 expulsado0',
  ]);
  const table = within(found).getByRole('table', { name: /^Probabilidades a 90 minutos/ });
  expect(within(table).getAllByRole('row').map((row) => row.textContent)).toEqual([
    'ResultadoEn vivoAntes',
    'Gana Local Sintético 182,0 %48,0 %',
    'Empate13,0 %28,0 %',
    'Gana Visita Sintética 15,0 %24,0 %',
  ]);
  expect(found.textContent).toContain('M3 · Dixon-Coles');
});

test('the champion stands in when there is no goals model', async () => {
  const pre = liveMatch(1).pre_match!;
  open(board([liveMatch(1, { pre_match: { ...pre, goals_model: null } })]));
  const found = await card();
  expect(found.textContent).toContain('M1 · Elo');
  expect(found.textContent).toContain('51,2 %');
});

test('unknown is never written as zero', async () => {
  const seen = liveSeen({ minute: null, score: null, red_cards: null });
  open(
    board([
      liveMatch(1, {
        live: seen,
        prediction: null,
        pre_match: null,
        unavailable_reason: 'unknown_score',
      }),
    ]),
  );
  const found = await card();
  expect(found.textContent).toContain('minuto sin dato');
  expect(found.textContent).toContain('Expulsados: sin dato');
  expect(within(found).getByRole('list', { name: 'Marcador' }).textContent).not.toMatch(/0/);
  expect(found.textContent).toContain('marcador desconocido');
  expect(found.textContent).not.toContain('%');
});

test.each([
  ['not_observed', 'no se ha visto en vivo'],
  ['not_computed', 'todavía no se ha calculado'],
  ['cup_match', 'las copas no tienen modelo'],
  ['status_not_in_play', 'sólo se calcula en el primer tiempo'],
  ['minute_regressed', 'minuto anterior al ya visto'],
  ['no_pre_match_forecast', 'pronóstico publicado antes del inicio'],
  ['unknown_minute', 'minuto desconocido'],
  ['minute_90_or_later', 'desde el minuto 90'],
  ['unknown_score', 'marcador desconocido'],
  ['unknown_cards', 'no se sabe si hubo expulsiones'],
  ['algo_nuevo', '(algo_nuevo)'],
])('without a prediction the reason %s is said in words', async (reason, message) => {
  open(board([liveMatch(1, { prediction: null, unavailable_reason: reason })]));
  const found = await card();
  expect(found.textContent).toContain(message);
  // The pre-match one is still there to look at.
  expect(found.textContent).toContain('48,0 %');
});

test('a corrected and stale match is marked', async () => {
  open(board([liveMatch(1, { stale: true, live: liveSeen({ corrected: true }) })]));
  const found = await card();
  expect(found.textContent).toContain('Marcador corregido');
  expect(found.textContent).toContain('Atrasado');
  // Behind, so it is the last one, not the one of now.
  expect(found.textContent).toContain('Última en vivo');
});

test('matches are grouped by what is happening to them', async () => {
  open(
    board([
      liveMatch(1, { phase: 'finished', status: 'FT', result: { home: 2, away: 1 } }),
      scheduled(2),
      liveMatch(3),
      liveMatch(4, { phase: 'unconfirmed' }),
      liveMatch(5, { phase: 'interrupted', status: 'SUSP' }),
      scheduled(6, { phase: 'not_played', status: 'PST' }),
    ]),
  );
  await card();
  const headings = screen.getAllByRole('heading', { level: 2 }).map((one) => one.textContent);
  expect(headings).toEqual([
    'En juego',
    'Interrumpidos',
    'Sin confirmar',
    'Por jugar',
    'Terminados',
    'No jugados',
  ]);
  const finished = await card(1);
  expect(finished.textContent).toContain('Finalizado');
  expect(finished.textContent).toContain('Resultado a los 90 minutos');
  expect(within(finished).getByRole('list', { name: 'Marcador' }).textContent).toMatch(/2.*1$/);
  const pending = await card(2);
  expect(pending.textContent).toContain('Por jugar · 14:00');
  expect(within(pending).getByRole('list', { name: 'Marcador' }).textContent).not.toMatch(/\d$/);
  expect((await card(4)).textContent).toContain('Sin confirmar');
  expect((await card(6)).textContent).toContain('Aplazado');
});

const history = (...pages: Schemas['LiveHistory'][]) =>
  stubApi((url) => {
    if (url.pathname === '/api/v1/live') return { body: board() };
    if (url.pathname !== '/api/v1/fixtures/1/live') return undefined;
    return { body: pages[Number(url.searchParams.get('cursor') ?? 0)] };
  });
const chosen = () => screen.findByRole('region', { name: /^Partido elegido/ });
const first = liveState(1, { minute: 12, status: '1H', observed_at: '2098-01-02T19:12:00Z' });

test('the chosen match reads its whole history and shows it as a chart and a table', async () => {
  const api = history(
    liveHistory(1, [first], '1'),
    liveHistory(1, [
      liveState(2, { score: null, red_cards: null, minute: null, prediction: null, unavailable_reason: 'unknown_score' }),
      liveState(3, { corrected: true, minute_regressed: true }),
    ]),
  );
  renderApp('/live?match=1');
  const region = await chosen();
  const table = await within(region).findByRole('table', { name: /^Cada cambio observado/ });
  expect(within(table).getAllByRole('row').slice(1).map((row) => row.textContent)).toEqual([
    '14:12Primer tiempo, min 121 – 00 – 182,0 %13,0 %5,0 %',
    '15:12Segundo tiempo, minuto sin datoSin datoSin datoSin predicción en vivo: marcador desconocido.',
    '15:12Segundo tiempo, min 571 – 00 – 182,0 %13,0 %5,0 %',
  ]);
  expect(within(region).getByRole('img', { name: /^Evolución de las probabilidades/ })).toBeTruthy();
  expect(within(region).getByRole('list', { name: 'Correcciones y avisos' }).textContent).toBe(
    '15:12: Marcador corregido: se anuló un gol.15:12: El minuto informado retrocedió.',
  );
  expect(region.textContent).toContain('no hay cronología de eventos');
  expect(region.textContent).toContain('suplente o alguien del banco');
  expect(within(region).getByRole('link', { name: 'Ver la página del partido' }).getAttribute('href')).toBe('/fixtures/1');
  expect(api.to('/fixtures/1/live').map((url) => url.searchParams.get('cursor'))).toEqual([null, '1']);
});

test('choosing a match puts it in the address and moves the reader to it; Back undoes it', async () => {
  history(liveHistory(1, [first]));
  const router = renderApp('/live');
  fireEvent.click(within(await card()).getByRole('link'));
  const region = await chosen();
  expect(router.state.location.search).toBe('?match=1');
  await waitFor(() => expect(document.activeElement).toBe(within(region).getByRole('heading', { level: 2 })));
  expect((await card()).querySelector('h3 a')!.getAttribute('aria-current')).toBe('true');
  await act(() => router.navigate(-1));
  expect(router.state.location.search).toBe('');
  expect(screen.queryByRole('region', { name: /^Partido elegido/ })).toBeNull();
});

test('a chosen match that is not on the board is not asked for', async () => {
  const api = history();
  renderApp('/live?match=99');
  expect(await screen.findByText(/no está entre los de hoy/)).toBeTruthy();
  expect(api.to('/fixtures/99/live')).toEqual([]);
});

test('a chosen match without stored states says so, without a chart', async () => {
  history(liveHistory(1, []));
  renderApp('/live?match=1');
  const region = await chosen();
  expect(await within(region).findByText('Todavía no hay observaciones de este partido.')).toBeTruthy();
  expect(within(region).queryByRole('img')).toBeNull();
});

test('a failed refresh keeps what was on screen', async () => {
  let down = false;
  stubApi((url) => {
    if (url.pathname !== '/api/v1/live') return undefined;
    return down ? failure(503, 'database_unavailable') : { body: board() };
  });
  const client = createQueryClient({ retryDelay: 0 });
  renderApp('/live', client);
  await card();
  down = true;
  await act(() => client.invalidateQueries({ queryKey: ['live'] }));
  expect((await screen.findByRole('alert')).textContent).toContain('se muestra la respuesta anterior');
  expect(await card()).toBeTruthy();
});
