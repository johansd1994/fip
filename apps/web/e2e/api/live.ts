// The invented match day of the live screen, one match for each thing it has to show.
import type { Schemas } from '../../src/lib/api';
import {
  board,
  liveHistory,
  liveMatch,
  liveSeen,
  liveState,
  scheduled,
} from '../../src/test/live.ts';
import { CUP, LEAGUE, teams } from './league.ts';

const between = (home: number) => ({ league: LEAGUE, home: teams[home], away: teams[home + 1] });

export const liveMatches: Schemas['LiveMatch'][] = [
  liveMatch(1, { ...between(0), live: liveSeen({ corrected: true }), stale: true }),
  liveMatch(2, {
    ...between(2),
    league: CUP,
    live: liveSeen({ red_cards: null, minute: 45, status: 'HT' }),
    prediction: null,
    unavailable_reason: 'cup_match',
    pre_match: null,
  }),
  scheduled(3, between(4)),
  liveMatch(4, {
    ...between(6),
    status: 'FT',
    phase: 'finished',
    result: { home: 1, away: 0 },
    prediction: null,
    unavailable_reason: 'status_not_in_play',
  }),
];

export const liveBoard = (extra: Partial<Schemas['LiveBoard']> = {}) =>
  board(liveMatches, { synthetic: true, source: ['synthetic_replay'], stale: true, ...extra });

export const history = (id: number) =>
  liveHistory(id, [
    liveState(1, { status: '1H', minute: 20, score: { home: 0, away: 0 } }),
    liveState(2, { score: { home: 2, away: 0 } }),
    liveState(3, { corrected: true }),
    liveState(4, { minute: 91, prediction: null, unavailable_reason: 'minute_90_or_later' }),
  ]);
