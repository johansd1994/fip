// Synthetic team metrics. Invented ids, names and figures only.
import type { Schemas } from '../lib/api';
import { fixtures, leagues, match, type Reply } from './payloads.ts';

const META = {
  as_of: '2025-01-15T12:00:00Z',
  source: ['api_football'],
  freshness: { status: 'closed' as const, observed_at: '2025-01-15T12:00:00Z' },
};

export const teamList: Schemas['TeamCollection'] = {
  ...META,
  next_cursor: null,
  items: [
    { id: 10, name: 'Club Sintético A' },
    { id: 11, name: 'Club Sintético B' },
  ],
};

export const squad: Schemas['TeamSquad'] = {
  ...META,
  team: { id: 10, name: 'Club Sintético A' },
  season: '2025',
  items: [
    {
      player: { id: 100, name: 'Jugador Sintético' },
      position: 'goalkeeper',
      shirt_number: 1,
      last_sheet_at: '2025-01-11T20:00:00Z',
      statistics_matches: 3,
      minutes: 270,
    },
    {
      player: { id: 101, name: 'Suplente Sintético' },
      position: null,
      shirt_number: null,
      last_sheet_at: '2025-01-11T20:00:00Z',
      statistics_matches: 0,
      minutes: null,
    },
  ],
};

type Result = [goalsFor: number, goalsAgainst: number, league: number, shots?: number];

export function series(results: Result[], season = '2024'): Schemas['MatchMetrics'][] {
  return results.map(([goals_for, goals_against, league_id, shots], index) => ({
    fixture_id: 100 + index,
    kickoff_at: `2024-09-${String(index + 1).padStart(2, '0')}T20:00:00Z`,
    league_id,
    season,
    opponent: { id: 50 + index, name: `Rival Inventado ${index + 1}` },
    is_home: index % 2 === 0,
    goals_for,
    goals_against,
    points: goals_for > goals_against ? 3 : goals_for === goals_against ? 1 : 0,
    shots: shots ?? null,
    xg: null,
    xg_provider: null,
  }));
}

export function teamMetrics(
  id: number,
  name: string,
  found: Schemas['MatchMetrics'][],
  fixturesStored = found.length,
): Schemas['TeamMetrics'] {
  const empty = { value: null, n: 0 };
  // Only the series is read by the screen; the totals are its sums.
  return {
    ...META,
    team: { id, name },
    metric_version: 'team_match_metrics-1',
    kpis: {
      matches: found.length,
      wins: null, draws: null, losses: null, points: null,
      goals_for: null, goals_against: null,
      points_avg: empty, goals_for_avg: empty, goals_against_avg: empty,
      shots_avg: empty, xg_avg: empty,
    },
    series: found,
    coverage: { fixtures: fixturesStored, with_metrics: found.length, with_shots: 0, with_xg: 0 },
  };
}

// Points 3,1,0,3,3,1,3: the five-match average is 2 at match 5, 1.6 at 6 and 2 at 7.
export const first = teamMetrics(
  10,
  'Club Sintético A',
  series([[2, 0, 1, 10], [1, 1, 1, 0], [0, 2, 1], [3, 1, 1], [1, 0, 1], [2, 2, 2], [4, 0, 2]]),
  8,
);
export const second = teamMetrics(11, 'Club Sintético B', series([[0, 1, 1], [1, 1, 1], [2, 1, 1]]));

const twoLeagues: Schemas['LeagueCollection'] = {
  ...leagues,
  items: [leagues.items[0], { ...leagues.items[1], seasons: leagues.items[0].seasons }],
};

export function teamReplies(url: URL): Reply | undefined {
  switch (url.pathname) {
    case '/api/v1/leagues':
      return { body: twoLeagues };
    case '/api/v1/teams':
      return { body: teamList };
    case '/api/v1/teams/10/metrics':
      return { body: first };
    case '/api/v1/teams/10/squad':
      return { body: squad };
    case '/api/v1/teams/11/squad':
      return { body: { ...squad, team: { id: 11, name: 'Club Sintético B' }, items: [] } };
    case '/api/v1/teams/11/metrics':
      return { body: second };
    case '/api/v1/fixtures':
      return { body: fixtures([match(1)]) };
  }
}
