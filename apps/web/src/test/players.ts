// Synthetic players. Invented ids, names and figures only.
import type { Schemas } from '../lib/api';
import { leagues, type Reply } from './payloads.ts';

const META = {
  as_of: '2025-01-15T12:00:00Z',
  source: ['api_football'],
  freshness: { status: 'closed' as const, observed_at: '2025-01-15T12:00:00Z' },
};

export const player = (
  id: number,
  name: string,
  team: string,
  statistics_matches: number,
  previous_teams: Schemas['PreviousTeam'][] = [],
): Schemas['Player'] => ({
  id,
  name,
  current_team: team ? { id: 10, name: team, last_sheet_at: '2025-01-11T20:00:00Z' } : null,
  previous_teams,
  statistics_matches,
});

const BEFORE = [{ id: 12, name: 'Club Sintético C', seasons: ['2024', '2023'] }];

export const found = (
  items: Schemas['Player'][],
  next_cursor: string | null = null,
): Schemas['PlayerCollection'] => ({ ...META, items, next_cursor });

export const homonyms = found([
  player(100, 'Jugador Repetido', 'Club Sintético A', 3),
  player(101, 'Jugador Repetido', '', 0, BEFORE),
]);

export const playerMetrics: Schemas['PlayerMetrics'] = {
  ...META,
  player: { id: 100, name: 'Jugador Repetido' },
  current_team: homonyms.items[0].current_team,
  previous_teams: BEFORE,
  availability: 'available',
  matches: 3,
  minutes: { total: 180, n: 2 },
  statistics: [
    { code: 'games.captain', unit: 'flag', total: 1, average: { value: 0.3333, n: 3 }, per90: null },
    { code: 'games.rating', unit: 'rating', total: null, average: { value: 6.55, n: 2 }, per90: null },
    {
      code: 'goals.total', unit: 'count', total: null, average: { value: null, n: 0 },
      per90: { value: null, n: 0, minutes: null },
    },
    {
      code: 'passes.total', unit: 'count', total: 90, average: { value: 30, n: 3 },
      per90: { value: 45, n: 2, minutes: 180 },
    },
    {
      code: 'shots.total', unit: 'count', total: 0, average: { value: 0, n: 1 },
      per90: { value: 0, n: 1, minutes: 90 },
    },
  ],
  coverage: { fixtures_collected: 4 },
};

export function playerReplies(url: URL): Reply | undefined {
  switch (url.pathname) {
    case '/api/v1/leagues':
      return { body: leagues };
    case '/api/v1/players':
      return { body: homonyms };
    case '/api/v1/players/100/metrics':
      return { body: playerMetrics };
  }
}
