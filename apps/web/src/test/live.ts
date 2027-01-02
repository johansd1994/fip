// Synthetic live board and history. Invented ids, names and figures only. Free of test
// tooling, so that the end-to-end tests can answer with them too.
import type { Schemas } from '../lib/api';
import { upcomingPrediction } from './upcoming.ts';

/** 15:12 in Bogota. */
export const SEEN = '2098-01-02T20:12:00Z';

export const inPlay = (home: number, draw: number, away: number): Schemas['InPlayPrediction'] => ({
  model_version: 'in_play-x',
  probabilities: { home, draw, away },
  computed_at: SEEN,
});

export const liveSeen = (extra: Partial<Schemas['LiveSeen']> = {}): Schemas['LiveSeen'] => ({
  status: '2H',
  minute: 57,
  added_time: null,
  score: { home: 1, away: 0 },
  red_cards: { home: 0, away: 1 },
  observed_at: SEEN,
  changed_at: SEEN,
  corrected: false,
  minute_regressed: false,
  ...extra,
});

export function liveMatch(
  id: number,
  extra: Partial<Schemas['LiveMatch']> = {},
): Schemas['LiveMatch'] {
  return {
    id,
    kickoff_at: '2098-01-02T19:00:00Z',
    league: { id: 1, name: 'Liga Sintética' },
    season: '2097',
    home: { id: 10, name: `Local Sintético ${id}` },
    away: { id: 11, name: `Visita Sintética ${id}` },
    status: '2H',
    phase: 'in_play',
    stale: false,
    result: null,
    live: liveSeen(),
    prediction: inPlay(0.82, 0.13, 0.05),
    unavailable_reason: null,
    pre_match: upcomingPrediction(),
    ...extra,
  };
}

/** A match that has not been observed yet. */
export const scheduled = (id: number, extra: Partial<Schemas['LiveMatch']> = {}) =>
  liveMatch(id, {
    status: 'NS',
    phase: 'scheduled',
    live: null,
    prediction: null,
    unavailable_reason: 'not_observed',
    ...extra,
  });

export const worker = (extra: Partial<Schemas['LiveWorker']> = {}): Schemas['LiveWorker'] => ({
  state: 'active',
  alive: true,
  heartbeat_at: SEEN,
  interval_seconds: 300,
  next_poll_at: '2098-01-02T20:17:00Z',
  error_code: null,
  ...extra,
});

export function board(
  items: Schemas['LiveMatch'][] = [liveMatch(1)],
  extra: Partial<Schemas['LiveBoard']> = {},
): Schemas['LiveBoard'] {
  return {
    date: '2098-01-02',
    generated_at: SEEN,
    synthetic: false,
    stale: false,
    last_sequence: 7,
    worker: worker(),
    quota: { used: 12, limit: 50, remaining: 38, blocked_until: null },
    items,
    as_of: SEEN,
    source: ['api_football'],
    ...extra,
  };
}

export function liveState(
  revision: number,
  extra: Partial<Schemas['LiveStateItem']> = {},
): Schemas['LiveStateItem'] {
  const { changed_at, ...seen } = liveSeen();
  return {
    ...seen,
    revision_no: revision,
    observed_at: changed_at,
    prediction: inPlay(0.82, 0.13, 0.05),
    unavailable_reason: null,
    ...extra,
  };
}

export const liveHistory = (
  fixtureId: number,
  items: Schemas['LiveStateItem'][],
  next_cursor: string | null = null,
): Schemas['LiveHistory'] => ({
  fixture_id: fixtureId,
  synthetic: false,
  items,
  next_cursor,
  as_of: SEEN,
  source: ['api_football'],
  freshness: { status: 'fresh', observed_at: SEEN },
});
