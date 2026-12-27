// Synthetic state of the data. Invented ids, names and figures only.
import type { Schemas } from '../lib/api';
import type { Reply } from './payloads.ts';

const META = {
  as_of: '2025-01-15T12:00:00Z',
  source: ['api_football'],
  freshness: { status: 'closed' as const, observed_at: '2025-01-15T12:00:00Z' },
};

export const quota: Schemas['Quota'] = {
  ...META,
  provider: 'api_football',
  utc_day: '2025-01-15',
  attempted_utc_day: 7,
  daily_limit: 90,
  per_minute_limit: 8,
  attempted_last_24h: 12,
  attempted_last_minute: 1,
  remaining_last_24h: 78,
  blocked_until: null,
  observed: { at: '2025-01-15T12:00:00Z', daily_remaining: 85, minute_remaining: null },
};

const count = (covered: number) => ({
  covered,
  total: 380,
  observed_at: '2025-01-15T12:00:00Z',
  provider: 'api_football',
});

export const coverage = (
  items: Schemas['Coverage'][] = [
    {
      league: { id: 1, name: 'Liga Sintética' },
      season: '2024',
      fixtures: 380,
      coverage: { injuries: count(380), events: count(4), statistics: count(0), lineups: null, players: null },
    },
  ],
  next_cursor: string | null = null,
): Schemas['CoverageCollection'] => ({ ...META, items, next_cursor });

export const run = (id: number, extra: Partial<Schemas['Run']> = {}): Schemas['Run'] => ({
  run_id: `00000000-0000-0000-0000-00000000000${id}`,
  provider: 'api_football',
  command: `comando sintético ${id}`,
  state: 'succeeded',
  started_at: '2025-01-15T12:00:00Z',
  finished_at: '2025-01-15T12:05:00Z',
  request_count: 0,
  stored_count: 1234,
  error_code: null,
  ...extra,
});

export const runs = (
  items: Schemas['Run'][],
  next_cursor: string | null = null,
): Schemas['RunCollection'] => ({ ...META, items, next_cursor });

export const job = (
  state: Schemas['JobState'],
  extra: Partial<Schemas['JobStatus']> = {},
): Schemas['JobStatus'] => ({
  job_id: 'job-1',
  type: 'refresh_metrics',
  state,
  attempts: state === 'queued' ? 0 : 1,
  max_attempts: 3,
  created_at: '2025-01-15T12:00:00Z',
  updated_at: '2025-01-15T12:00:00Z',
  started_at: null,
  finished_at: null,
  error_code: null,
  ...extra,
});

export function dataReplies(url: URL): Reply | undefined {
  switch (url.pathname) {
    case '/api/v1/data/quota':
      return { body: quota };
    case '/api/v1/data/coverage':
      return { body: coverage() };
    case '/api/v1/data/runs':
      return { body: runs([run(1), run(2, { state: 'failed', error_code: 'SyntheticError', finished_at: null })]) };
  }
}
