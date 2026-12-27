// Synthetic API and app harness. Invented ids, names and figures only.
import { QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { createMemoryRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { vi } from 'vitest';
import { routes } from '../app/routes';
import type { Schemas } from '../lib/api';
import { createQueryClient } from '../lib/query';

const META = {
  as_of: '2025-01-15T12:00:00Z',
  source: ['api_football'],
  freshness: { status: 'closed' as const, observed_at: '2025-01-15T12:00:00Z' },
};

const season = (label: string, fixtures = 380): Schemas['SeasonCoverage'] => ({
  season: label,
  fixtures,
  first_kickoff_at: null,
  last_kickoff_at: null,
  coverage: {},
});

export const leagues: Schemas['LeagueCollection'] = {
  ...META,
  next_cursor: null,
  items: [
    { id: 1, name: 'Liga Sintética', country: 'Nowhere', seasons: [season('2023'), season('2024')] },
    // A later season without matches must not become the default.
    { id: 2, name: 'Copa Sintética', country: null, seasons: [season('2025', 0)] },
  ],
};

export function match(id: number, extra: Partial<Schemas['Fixture']> = {}): Schemas['Fixture'] {
  return {
    id,
    kickoff_at: '2024-08-18T01:30:00Z',
    status: 'FT',
    round: 'Regular Season - 3',
    stage: 'regular_season',
    league: { id: 1, name: 'Liga Sintética' },
    season: '2024',
    home: { id: 10, name: `Local Sintético ${id}` },
    away: { id: 11, name: `Visita Sintética ${id}` },
    score: { home: 2, away: 0 },
    observed_at: '2025-01-15T12:00:00Z',
    ...extra,
  };
}

export const fixtures = (
  items: Schemas['Fixture'][],
  next_cursor: string | null = null,
): Schemas['FixtureCollection'] => ({ ...META, items, next_cursor });

export const metrics: Schemas['LeagueMetrics'] = {
  ...META,
  league: { id: 1, name: 'Liga Sintética' },
  metric_version: 'team_match_metrics-1',
  kpis: {
    matches: 1234,
    home_wins: 600,
    draws: 334,
    away_wins: 300,
    goals: 3456,
    goals_avg: { value: 2.8006, n: 1234 },
    home_goals_avg: { value: 1.55, n: 1234 },
    away_goals_avg: { value: 1.25, n: 1234 },
    shots_avg: { value: 0, n: 3 },
    xg_avg: { value: null, n: 0 },
  },
  coverage: { fixtures: 1240, with_metrics: 1234, with_shots: 3, with_xg: 0 },
};

export type Reply = { status?: number; body: unknown; headers?: Record<string, string> };
export type Handler = (url: URL, init?: RequestInit) => Reply | Promise<Reply> | undefined;

export const failure = (status: number, code: string, requestId = 'req-synthetic-1'): Reply => ({
  status,
  body: { error: { code, message: `Fallo sintético ${code}.`, request_id: requestId, details: {} } },
});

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
