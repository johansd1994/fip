// Synthetic upcoming predictions and their performance. Invented ids, names and figures only.
import type { Schemas } from '../lib/api';

// Far ahead on purpose: a match of the past is shown as already started.
const COMPUTED = '2098-12-28T17:00:00Z';

export function upcomingPrediction(
  extra: Partial<Schemas['UpcomingPrediction']> = {},
): Schemas['UpcomingPrediction'] {
  return {
    computed_at: COMPUTED,
    published_at: COMPUTED,
    trained_through: '2098-12-27T19:00:00Z',
    warnings: [],
    champion: {
      model_version: 'm1-x',
      family: 'm1',
      probabilities: { home: 0.512, draw: 0.263, away: 0.225 },
    },
    goals_model: {
      model_version: 'm3-x',
      family: 'm3',
      probabilities: { home: 0.48, draw: 0.28, away: 0.24 },
      expected_goals: { home: 1.57, away: 0.93 },
      likeliest_scores: [
        { home: 1, away: 0, probability: 0.131 },
        { home: 1, away: 1, probability: 0.122 },
        { home: 2, away: 0, probability: 0.104 },
      ],
      over_2_5: 0.456,
    },
    clear_favourite: true,
    models_agree: true,
    ...extra,
  };
}

export function upcomingMatch(
  id: number,
  extra: Partial<Schemas['UpcomingFixture']> = {},
): Schemas['UpcomingFixture'] {
  return {
    id,
    kickoff_at: '2099-01-02T20:00:00Z',
    league: { id: 1, name: 'Liga Sintética' },
    season: '2098',
    home: { id: 10, name: `Local Sintético ${id}` },
    away: { id: 11, name: `Visita Sintética ${id}` },
    prediction: upcomingPrediction(),
    unavailable_reason: null,
    ...extra,
  };
}

export const upcomingCollection = (
  items: Schemas['UpcomingFixture'][],
  next_cursor: string | null = null,
  status: Schemas['FreshnessStatus'] = 'fresh',
): Schemas['UpcomingCollection'] => ({
  as_of: COMPUTED,
  source: ['api_football'],
  freshness: { status, observed_at: COMPUTED },
  items,
  next_cursor,
});

export function performance(matches = 140): Schemas['Performance'] {
  const none = matches === 0;
  const of = (share: number, loss: number, brier: number) => ({
    hits: none ? null : Math.round(matches * share),
    log_loss: none ? null : loss,
    brier: none ? null : brier,
  });
  return {
    as_of: none ? null : COMPUTED,
    source: none ? [] : ['api_football'],
    freshness: { status: none ? 'unknown' : 'fresh', observed_at: none ? null : COMPUTED },
    matches,
    enough_sample: matches >= 100,
    champion: { model_version: 'm1-x', family: 'm1', ...of(0.5, 0.988, 0.587) },
    goals_model: { model_version: 'm3-x', family: 'm3', ...of(0.49, 0.99, 0.589) },
    league_frequencies: of(0.43, 1.079, 0.652),
  };
}
