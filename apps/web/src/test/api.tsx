// Synthetic API and app harness. Invented ids, names and figures only.
import { QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { createMemoryRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { vi } from 'vitest';
import { routes } from '../app/routes';
import { createQueryClient } from '../lib/query';
import { failure, fixtures, leagues, match, metrics, type Handler, type Reply } from './payloads';

export * from './payloads';

export function stubApi(handler: Handler = () => undefined) {
  const calls: URL[] = [];
  vi.stubGlobal('fetch', async (input: string, init?: RequestInit) => {
    const url = new URL(input, 'http://localhost');
    calls.push(url);
    const reply = (await handler(url, init)) ?? defaults(url);
    init?.signal?.throwIfAborted();
    return new Response(JSON.stringify(reply.body), {
      status: reply.status ?? 200,
      headers: reply.headers,
    });
  });
  const to = (path: string) => calls.filter((url) => url.pathname === `/api/v1${path}`);
  return { calls, to };
}

function defaults(url: URL): Reply {
  if (url.pathname === '/api/v1/leagues') return { body: leagues };
  if (url.pathname === '/api/v1/fixtures') return { body: fixtures([match(1)]) };
  if (url.pathname === '/api/v1/leagues/1/metrics') return { body: metrics };
  return failure(404, 'not_found');
}

export function renderApp(path = '/dashboard', client = createQueryClient({ retryDelay: 0 })) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}
