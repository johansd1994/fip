// The invented next week of the end-to-end API. Dates follow today, so none has started.
import type { Schemas } from '../../src/lib/api';
import {
  cardForecast,
  cardPerformance,
  performance,
  upcomingMatch,
  upcomingPrediction,
} from '../../src/test/upcoming.ts';
import { CUP, LEAGUE, META, teams } from './league.ts';

const at = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString();

export const prediction = (extra: Partial<Schemas['UpcomingPrediction']> = {}) =>
  upcomingPrediction({
    computed_at: at(0),
    published_at: at(0),
    trained_through: at(-2),
    ...extra,
  });

export const cards = (extra: Partial<Schemas['Cards']> = {}) =>
  cardForecast({ computed_at: at(0), published_at: at(0), ...extra });

export const upcoming: Schemas['UpcomingFixture'][] = [
  upcomingMatch(1, { kickoff_at: at(1), home: teams[0], away: teams[1], prediction: prediction(), cards: cards() }),
  upcomingMatch(2, {
    kickoff_at: at(1.01),
    home: teams[2],
    away: teams[3],
    prediction: prediction({
      clear_favourite: false,
      models_agree: false,
      warnings: ['low_history', 'stale_results'],
    }),
    cards: cards({ warnings: ['low_history', 'stale_sheets'] }),
  }),
  upcomingMatch(3, {
    kickoff_at: at(2),
    league: CUP,
    home: teams[4],
    away: teams[5],
    prediction: null,
    unavailable_reason: 'competition_not_modelled',
  }),
  upcomingMatch(4, {
    kickoff_at: at(3),
    league: LEAGUE,
    home: teams[6],
    away: teams[7],
    prediction: null,
    unavailable_reason: 'not_computed',
  }),
];

export function upcomingReply(url: URL): Schemas['UpcomingCollection'] {
  const league = Number(url.searchParams.get('league'));
  const items = upcoming.filter((match) => !league || match.league.id === league);
  return { ...META, items, next_cursor: null };
}

export const performanceReply = (): Schemas['Performance'] => ({ ...performance(40), ...META });
export const cardPerformanceReply = (): Schemas['CardPerformance'] => ({
  ...cardPerformance(40),
  ...META,
});
