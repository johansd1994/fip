import { QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen } from '@testing-library/react';
import { StrictMode } from 'react';
import { createMemoryRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { routes } from '../../app/routes';
import type { Schemas } from '../../lib/api';
import { createQueryClient } from '../../lib/query';
import { renderApp, stubApi } from '../../test/api';
import { board, liveHistory, liveMatch, liveSeen, liveState } from '../../test/live';

class Socket {
  static all: Socket[] = [];
  static get last() {
    return Socket.all.at(-1)!;
  }
  onopen?: () => void;
  onmessage?: (event: { data: string }) => void;
  onclose?: () => void;
  closed = false;
  constructor(readonly url: string) {
    Socket.all.push(this);
  }
  close() {
    this.closed = true;
  }
  open = () => act(async () => this.onopen?.());
  drop = () => act(async () => this.onclose?.());
  send = (message: object) =>
    act(async () => {
      this.onmessage?.({ data: JSON.stringify(message) });
      await vi.advanceTimersByTimeAsync(500);
    });
}

const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

beforeEach(() => {
  Socket.all = [];
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.stubGlobal('WebSocket', Socket);
  vi.spyOn(Math, 'random').mockReturnValue(1);
});
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

const served = { board: board() as Schemas['LiveBoard'] };
function stub() {
  served.board = board();
  const api = stubApi((url) => {
    if (url.pathname === '/api/v1/live') return { body: served.board };
    if (url.pathname === '/api/v1/fixtures/1/live') return { body: liveHistory(1, [liveState(1)]) };
    return undefined;
  });
  return {
    boards: () => api.to('/live').length,
    histories: () => api.to('/fixtures/1/live').length,
  };
}
const status = () => screen.getByRole('region', { name: 'Estado del seguimiento' }).textContent;
const announced = () => document.querySelector('[aria-live="polite"]')!.textContent;

/** The page with its first answer and the socket opened. */
async function connected(path = '/live?match=1') {
  const reads = stub();
  renderApp(path);
  await screen.findByRole('region', { name: 'Estado del seguimiento' });
  await wait(10);
  await Socket.last.open();
  return reads;
}

test('it listens from the position of the board, at its own address', async () => {
  await connected();
  expect(Socket.all).toHaveLength(1);
  expect(Socket.last.url).toBe(`ws://${window.location.host}/api/v1/ws/live?last_sequence=7`);
  expect(status()).toContain('Conectado: los cambios llegan solos.');
});

test('a change reads the board again, and the history only of the open match', async () => {
  const reads = await connected();
  await wait(100);
  const [boards, histories] = [reads.boards(), reads.histories()];
  await Socket.last.send({ type: 'changed', sequence: 8, fixture_id: 2, change_type: 'state' });
  expect([reads.boards(), reads.histories()]).toEqual([boards + 1, histories]);
  await Socket.last.send({ type: 'changed', sequence: 9, fixture_id: 1, change_type: 'state' });
  expect([reads.boards(), reads.histories()]).toEqual([boards + 2, histories + 1]);
});

test('a reset reads everything again and goes on from its sequence', async () => {
  const reads = await connected();
  await wait(100);
  const [boards, histories] = [reads.boards(), reads.histories()];
  await Socket.last.send({ type: 'reset', last_sequence: 40 });
  expect([reads.boards(), reads.histories()]).toEqual([boards + 1, histories + 1]);
  await Socket.last.drop();
  await wait(1_100);
  expect(Socket.last.url).toMatch(/last_sequence=40$/);
});

test('the board and the open history are read every 30 seconds even when connected', async () => {
  const reads = await connected();
  await wait(100);
  const [boards, histories] = [reads.boards(), reads.histories()];
  await wait(30_000);
  expect([reads.boards(), reads.histories()]).toEqual([boards + 1, histories + 1]);
});

test('without the socket it asks every 30 seconds and retries ever later', async () => {
  const reads = await connected();
  await Socket.last.send({ type: 'changed', sequence: 8, fixture_id: 1, change_type: 'state' });
  await Socket.last.drop();
  expect(status()).toContain('Reconectando');
  expect(announced()).toBe('Se perdió la conexión en vivo.');
  for (const [after, sockets] of [[1_000, 2], [2_000, 3], [4_000, 4]]) {
    await wait(after - 100);
    expect(Socket.all).toHaveLength(sockets - 1);
    await wait(200);
    expect(Socket.all).toHaveLength(sockets);
    expect(Socket.last.url).toMatch(/last_sequence=8$/);
    await Socket.last.drop();
  }
  expect(status()).toContain('Sin conexión en vivo: consulta local cada 30 segundos');
  const [boards, histories] = [reads.boards(), reads.histories()];
  // Nothing else happens on the socket: only the timers ask.
  await wait(31_000);
  expect(reads.boards()).toBeGreaterThan(boards);
  expect(reads.histories()).toBeGreaterThan(histories);
});

test('the wait between attempts is jittered and has a ceiling', async () => {
  await connected();
  vi.mocked(Math.random).mockReturnValue(0);
  await Socket.last.drop();
  await wait(600); // Half of one second.
  expect(Socket.all).toHaveLength(2);
  for (let attempt = 0; attempt < 8; attempt += 1) {
    await Socket.last.drop();
    await wait(15_100); // Never more than half of 30 seconds with this draw.
  }
  expect(Socket.all).toHaveLength(10);
});

test('coming back reads everything again and starts the waits over', async () => {
  const reads = await connected();
  await Socket.last.drop();
  await wait(1_100);
  await wait(100);
  const [boards, histories] = [reads.boards(), reads.histories()];
  await Socket.last.open();
  await wait(100);
  expect([reads.boards(), reads.histories()]).toEqual([boards + 1, histories + 1]);
  expect(status()).toContain('Conectado');
  expect(announced()).toBe('');
  await Socket.last.send({ type: 'heartbeat', last_sequence: 7, database_available: false });
  expect(status()).toContain('la API no puede leer la base de datos');
  await Socket.last.drop();
  await wait(1_100);
  expect(Socket.all).toHaveLength(3);
});

test('only a score that changes is announced', async () => {
  await connected('/live');
  expect(announced()).toBe('');
  served.board = board([liveMatch(1, { live: liveSeen({ minute: 60 }) })]);
  await Socket.last.send({ type: 'changed', sequence: 8, fixture_id: 1, change_type: 'state' });
  await wait(100);
  expect(announced()).toBe('');
  served.board = board([liveMatch(1, { live: liveSeen({ score: { home: 2, away: 0 } }) })]);
  await Socket.last.send({ type: 'changed', sequence: 9, fixture_id: 1, change_type: 'state' });
  await wait(100);
  expect(announced()).toBe('Marcador: Local Sintético 1 2, Visita Sintética 1 0.');
});

test('the result at 90 minutes is announced as such, not as a new score', async () => {
  const score = { home: 2, away: 1 };
  await connected('/live');
  served.board = board([liveMatch(1, { live: liveSeen({ score }) })]);
  await Socket.last.send({ type: 'changed', sequence: 8, fixture_id: 1, change_type: 'state' });
  await wait(100);
  served.board = board([
    liveMatch(1, { phase: 'finished', result: { home: 1, away: 1 }, live: liveSeen({ score }) }),
  ]);
  await Socket.last.send({ type: 'changed', sequence: 9, fixture_id: 1, change_type: 'state' });
  await wait(100);
  expect(announced()).toBe(
    'Resultado a los 90 minutos: Local Sintético 1 1, Visita Sintética 1 1.',
  );
});

test('a channel that goes silent is taken as lost', async () => {
  await connected();
  await wait(40_000);
  await Socket.last.send({ type: 'heartbeat', last_sequence: 7, database_available: true });
  await wait(40_000);
  expect(Socket.all).toHaveLength(1);
  const silent = Socket.last;
  await wait(6_000);
  expect(status()).not.toContain('Conectado');
  expect(silent.closed).toBe(true);
  expect(Socket.all).toHaveLength(2);
  // Its close may arrive much later: it must not count as another loss.
  await Socket.last.open();
  await act(async () => silent.onclose?.());
  await wait(5_000);
  expect(status()).toContain('Conectado');
  expect(Socket.all).toHaveLength(2);
});

test('one socket under StrictMode, closed for good on leaving', async () => {
  stub();
  const router = createMemoryRouter(routes, { initialEntries: ['/live'] });
  const page = render(
    <StrictMode>
      <QueryClientProvider client={createQueryClient({ retryDelay: 0 })}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </StrictMode>,
  );
  await screen.findByRole('region', { name: 'Estado del seguimiento' });
  await wait(100);
  expect(Socket.all).toHaveLength(1);
  await Socket.last.open();
  page.unmount();
  expect(Socket.last.closed).toBe(true);
  await Socket.last.drop();
  await wait(60_000);
  expect(Socket.all).toHaveLength(1);
});
