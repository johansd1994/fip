// Synthetic payloads, free of test tooling so that the end-to-end API can serve them too.
// Invented ids, names and figures only. Relative imports keep their extension for Node.
import type { Schemas } from '../lib/api';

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
  last_result_at: null,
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
