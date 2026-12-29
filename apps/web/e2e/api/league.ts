// The invented competition behind the end-to-end API: every name and figure is made up.
import type { Schemas } from '../../src/lib/api';
import { match } from '../../src/test/payloads.ts';

export const META = {
  as_of: '2025-01-15T12:00:00Z',
  source: ['datos sintéticos'],
  freshness: { status: 'closed' as const, observed_at: '2025-01-15T12:00:00Z' },
};

export const teams: Schemas['Ref'][] = [
  'Atlético Inventado',
  'Deportivo Ficticio',
  'Unión Imaginaria',
  'Real Supuesto',
  'Sporting Sintético',
  'Club Quimera',
  'Racing Fábula',
  'Estrella Hipotética',
].map((name, index) => ({ id: 10 + index, name }));

export const LEAGUE = { id: 1, name: 'Liga Sintética' };
export const CUP = { id: 2, name: 'Copa Sintética' };

const season = (label: string, fixtures: number): Schemas['SeasonCoverage'] => ({
  season: label,
  fixtures,
  first_kickoff_at: null,
  last_kickoff_at: null,
  last_result_at: null,
  coverage: {},
});

/** One match every two days from 1 August 2024, the last eight of them in the cup. */
export const matches: Schemas['Fixture'][] = Array.from({ length: 56 }, (_, index) => {
  const home = teams[index % 8];
  const away = teams[(index + 1 + (Math.floor(index / 8) % 6)) % 8];
  const league = index < 48 ? LEAGUE : CUP;
  return match(index + 1, {
    kickoff_at: new Date(Date.UTC(2024, 7, 1 + index * 2, 20)).toISOString(),
    round: `Regular Season - ${Math.floor(index / 4) + 1}`,
    league,
    home,
    away,
    score: { home: (index * 7 + 2) % 4, away: (index * 5 + 1) % 3 },
    observed_at: META.freshness.observed_at,
  });
});

export const leagues: Schemas['LeagueCollection'] = {
  ...META,
  next_cursor: null,
  items: [
    { ...LEAGUE, country: 'Ningún país', seasons: [season('2023', 0), season('2024', 48)] },
    { ...CUP, country: null, seasons: [season('2024', 8)] },
  ],
};
