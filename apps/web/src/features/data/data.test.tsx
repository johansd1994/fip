import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { failure, renderApp, stubApi, type Handler, type Reply } from '../../test/api';
import * as synthetic from '../../test/data';

afterEach(() => {
  vi.useRealTimers();
});

const stub = (handler: Handler = () => undefined) =>
  stubApi((url, init) => handler(url, init) ?? synthetic.dataReplies(url));
const rowsOf = (table: HTMLElement) =>
  within(table).getAllByRole('row').map((row) => [...row.children].map((cell) => cell.textContent));
const table = (name: string) => screen.findByRole('table', { name });
const button = (name: string | RegExp) => screen.getByRole('button', { name });
const ask = (name = 'Recalcular métricas') => fireEvent.click(button(name));
const confirm = () => fireEvent.click(button('Confirmar y encolar'));
const jobs = () => screen.getByRole('region', { name: 'Trabajos locales' });
const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

/** The job endpoints: each poll takes the next state, the last one repeats. */
function queue(states: Parameters<typeof synthetic.job>[0][] = ['queued']) {
  const posts: { type: string; idempotency_key: string }[] = [];
  let polls = 0;
  const handler: Handler = (url, init) => {
    if (url.pathname === '/api/v1/jobs' && init?.method === 'POST') {
      posts.push(JSON.parse(init.body as string));
      return { status: 202, body: { job_id: 'job-1', state: 'queued' } };
    }
    if (url.pathname === '/api/v1/jobs/job-1') {
      const state = states[Math.min(polls++, states.length - 1)];
      return { body: synthetic.job(state, state === 'failed' ? { error_code: 'SyntheticError', attempts: 3 } : {}) };
    }
  };
  return { posts, handler, polls: () => polls };
}

test('quota says what was used and what is left, from the API', async () => {
  stub();
  renderApp('/data');
  expect(rowsOf(await table('Cuota del proveedor'))).toEqual([
    ['Usadas en las últimas 24 horas', '12 de 90'],
    ['Disponibles en las últimas 24 horas', '78'],
    ['Usadas en el último minuto', '1 de 8'],
    ['Intentos en el día UTC 2025-01-15', '7'],
    ['Bloqueo del proveedor', 'Sin bloqueo registrado'],
    ['Saldo diario que informó el proveedor', '85 (al 15/01/2025, 07:00)'],
    ['Saldo por minuto que informó el proveedor', 'Sin dato'],
  ]);
  expect(document.title).toBe('Datos · FIP');
  expect(screen.getByText(/plan gratuito/).textContent).toContain('90 solicitudes');
});

test('coverage tells never collected from zero', async () => {
  stub();
  renderApp('/data');
  expect(rowsOf(await table('Cobertura'))).toEqual([
    ['Competición', 'Temporada', 'Partidos', 'Lesiones', 'Eventos', 'Estadísticas', 'Alineaciones', 'Jugadores'],
    ['Liga Sintética', '2024/25', '380', '380 de 380', '4 de 380', '0 de 380', 'Nunca recopilado', 'Nunca recopilado'],
  ]);
});

test('coverage reads every page', async () => {
  const second = { league: { id: 2, name: 'Copa Sintética' }, season: '2023', fixtures: 2, coverage: {} };
  stub((url) =>
    url.pathname === '/api/v1/data/coverage'
      ? { body: url.searchParams.get('cursor') ? synthetic.coverage([second]) : synthetic.coverage(undefined, 'next') }
      : undefined);
  renderApp('/data');
  await waitFor(async () => expect(rowsOf(await table('Cobertura'))).toHaveLength(3));
  expect(rowsOf(await table('Cobertura'))[2].slice(3)).toEqual(Array(5).fill('Nunca recopilado'));
});

test('runs show their state and are paged and filtered', async () => {
  const api = stub((url) => {
    if (url.pathname !== '/api/v1/data/runs') return;
    if (url.searchParams.get('state')) return { body: synthetic.runs([]) };
    return url.searchParams.get('cursor')
      ? { body: synthetic.runs([synthetic.run(3)]) }
      : { body: synthetic.runs([synthetic.run(1), synthetic.run(2, { state: 'failed', error_code: 'SyntheticError', finished_at: null })], 'next') };
  });
  renderApp('/data');
  const rows = rowsOf(await table('Ingestas'));
  expect(rows[1]).toEqual(
    ['15/01/2025, 07:00', '15/01/2025, 07:05', 'comando sintético 1', 'Terminada', '0', '1.234', '—'],
  );
  expect(rows[2].slice(1, 4)).toEqual(['Sin terminar', 'comando sintético 2', 'Fallida']);
  expect(rows[2][6]).toBe('SyntheticError');
  fireEvent.click(button('Cargar más ingestas'));
  await waitFor(async () => expect(rowsOf(await table('Ingestas'))).toHaveLength(4));
  expect(screen.queryByRole('button', { name: 'Cargar más ingestas' })).toBeNull();
  fireEvent.change(screen.getByRole('combobox', { name: 'Estado de la ingesta' }), { target: { value: 'stopped' } });
  expect(await screen.findByText('No hay ingestas con este estado.')).toBeTruthy();
  expect(api.to('/data/runs').at(-1)!.searchParams.get('state')).toBe('stopped');
});

test('the page says ingestion is run by command and asks the provider nothing', async () => {
  const api = stub();
  renderApp('/data');
  await table('Ingestas');
  await table('Cobertura');
  expect(screen.getByText(/ingesta se ejecuta por comando/)).toBeTruthy();
  expect(api.calls.every((url) => url.origin === 'http://localhost' && url.pathname.startsWith('/api/v1/'))).toBe(true);
  expect(document.querySelectorAll('img, picture, image, iframe, [src], [srcset]')).toHaveLength(0);
  expect(document.body.innerHTML).not.toMatch(/https?:\/\/(?!localhost:5173|127\.0\.0\.1:5173)|url\(/);
});

test('a job is only sent after confirming what it does', async () => {
  const found = queue();
  stub(found.handler);
  renderApp('/data');
  await table('Cuota del proveedor');
  ask('Reconstruir features');
  expect(screen.getByRole('group', { name: 'Confirmar: Reconstruir features' }).textContent).toContain('temporada sellada');
  fireEvent.click(button('Cancelar'));
  expect(screen.queryByRole('group', { name: /Confirmar/ })).toBeNull();
  ask();
  expect(screen.getByRole('group', { name: 'Confirmar: Recalcular métricas' }).textContent).toContain('no consulta al proveedor');
  expect(found.posts).toEqual([]);
  confirm();
  await waitFor(() => expect(found.posts).toHaveLength(1));
  expect(found.posts[0].type).toBe('refresh_metrics');
  expect(found.posts[0].idempotency_key).toMatch(/^[A-Za-z0-9._:-]{8,100}$/);
});

test('a double click sends one job', async () => {
  const found = queue();
  stub(found.handler);
  renderApp('/data');
  await table('Cuota del proveedor');
  ask();
  const send = button('Confirmar y encolar');
  fireEvent.click(send);
  fireEvent.click(send);
  await waitFor(() => expect(jobs().textContent).toContain('En cola'));
  expect(found.posts).toHaveLength(1);
});

test('retrying the same intent reuses its key and a new one does not', async () => {
  const keys: string[] = [];
  let fail = true;
  const found = queue();
  stub((url, init) => {
    if (init?.method === 'POST') {
      keys.push(JSON.parse(init.body as string).idempotency_key);
      if (fail) return failure(503, 'database_unavailable');
    }
    return found.handler(url, init);
  });
  renderApp('/data');
  await table('Cuota del proveedor');
  ask();
  confirm();
  await waitFor(() => expect(jobs().textContent).toContain('database_unavailable'));
  fail = false;
  confirm();
  await waitFor(() => expect(jobs().textContent).toContain('En cola'));
  ask();
  confirm();
  await waitFor(() => expect(keys).toHaveLength(3));
  expect(keys[0]).toBe(keys[1]);
  expect(keys[2]).not.toBe(keys[0]);
});

/** POSTs answer only when released, so that a job can be seen in flight. */
function held() {
  const keys: string[] = [];
  const releases: ((reply: Reply) => void)[] = [];
  const found = queue();
  const handler: Handler = (url, init) => {
    if (init?.method !== 'POST') return found.handler(url, init);
    keys.push(JSON.parse(init.body as string).idempotency_key);
    return new Promise<Reply>((resolve) => releases.push(resolve));
  };
  const answer = (reply: Reply) => act(async () => releases.shift()!(reply));
  return { keys, handler, answer };
}
const accepted = { status: 202, body: { job_id: 'job-1', state: 'queued' } };

test('no other job can be started while one is being sent', async () => {
  const api = held();
  stub(api.handler);
  renderApp('/data');
  await table('Cuota del proveedor');
  ask();
  confirm();
  await waitFor(() => expect(api.keys).toHaveLength(1));
  for (const name of ['Recalcular métricas', 'Reconstruir features', 'Confirmar y encolar', 'Cancelar']) {
    expect((button(name) as HTMLButtonElement).disabled).toBe(true);
  }
  ask('Reconstruir features');
  expect(screen.getByRole('group', { name: /Confirmar/ }).getAttribute('aria-label')).toBe('Confirmar: Recalcular métricas');
  await api.answer(accepted);
  await waitFor(() => expect(screen.queryByRole('group', { name: /Confirmar/ })).toBeNull());
  expect((button('Reconstruir features') as HTMLButtonElement).disabled).toBe(false);
});

test('after an unanswered request, asking the same type again keeps its key', async () => {
  const api = held();
  stub(api.handler);
  renderApp('/data');
  await table('Cuota del proveedor');
  const send = async (name: string, reply: Reply) => {
    const sent = api.keys.length;
    ask(name);
    confirm();
    await waitFor(() => expect(api.keys.length).toBeGreaterThan(sent));
    await api.answer(reply);
  };
  const lost = failure(503, 'database_unavailable');
  await send('Recalcular métricas', lost);
  await waitFor(() => expect(jobs().textContent).toContain('database_unavailable'));
  // The other type has its own key and does not show this failure.
  ask('Reconstruir features');
  expect(screen.getByRole('group', { name: /Confirmar/ }).textContent).not.toContain('database_unavailable');
  await send('Recalcular métricas', lost);
  await waitFor(() => expect(api.keys).toHaveLength(2));
  expect(api.keys[1]).toBe(api.keys[0]);
  // Cancelling is what gives the key up.
  await waitFor(() => expect((button('Cancelar') as HTMLButtonElement).disabled).toBe(false));
  fireEvent.click(button('Cancelar'));
  await send('Recalcular métricas', accepted);
  expect(api.keys[2]).not.toBe(api.keys[0]);
});

test.each([
  [403, 'jobs_disabled', /JOBS_ENABLED=true.*reinicia la API.*src\.pipelines\.jobs\.cli work/],
  [403, 'origin_not_allowed', /CORS_ORIGINS/],
  [409, 'idempotency_conflict', /otro tipo de trabajo/],
  [413, 'payload_too_large', /demasiado grande/],
])('a %i %s is explained', async (status, code, explained) => {
  stub((_, init) => (init?.method === 'POST' ? failure(status, code) : undefined));
  renderApp('/data');
  await table('Cuota del proveedor');
  ask();
  confirm();
  await waitFor(() => expect(jobs().textContent).toMatch(explained));
  expect(jobs().textContent).toContain('req-synthetic-1');
  expect(screen.queryByRole('list', { name: 'Trabajos pedidos en esta página' })).toBeNull();
});

test.each([
  ['succeeded', 'Terminado'],
  ['failed', 'Fallido'],
] as const)('polling follows the job until it is %s and stops', async (last, shown) => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const found = queue(['queued', 'running', last]);
  stub(found.handler);
  renderApp('/data');
  await table('Cuota del proveedor');
  ask();
  confirm();
  await waitFor(() => expect(jobs().textContent).toContain('En cola'));
  await wait(2100);
  await waitFor(() => expect(jobs().textContent).toContain('En curso'));
  await wait(2100);
  await waitFor(() => expect(jobs().textContent).toContain(shown));
  if (last === 'failed') expect(jobs().textContent).toContain('SyntheticError');
  await wait(20_000);
  expect(found.polls()).toBe(3);
});

test('polling stops when the page is left', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const found = queue();
  stub(found.handler);
  const router = renderApp('/data');
  await table('Cuota del proveedor');
  ask();
  confirm();
  await waitFor(() => expect(found.polls()).toBe(1));
  await act(() => router.navigate('/live'));
  await wait(20_000);
  expect(found.polls()).toBe(1);
});

test('polling stops on an error and can be resumed', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let polls = 0;
  let down = true;
  const found = queue(['succeeded']);
  stub((url, init) => {
    if (url.pathname === '/api/v1/jobs/job-1') {
      polls += 1;
      if (down) return failure(404, 'not_found');
    }
    return found.handler(url, init);
  });
  renderApp('/data');
  await table('Cuota del proveedor');
  ask();
  confirm();
  await waitFor(() => expect(jobs().textContent).toContain('not_found'));
  await wait(20_000);
  expect(polls).toBe(1);
  down = false;
  fireEvent.click(within(jobs()).getByRole('button', { name: 'Reintentar' }));
  await waitFor(() => expect(jobs().textContent).toContain('Terminado'));
});
