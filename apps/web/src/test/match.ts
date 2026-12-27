// Synthetic match detail. Invented ids, names and figures only.
import type { Schemas } from '../lib/api';
import type { Reply } from './payloads.ts';

const META = {
  as_of: null,
  source: ['api_football'],
  freshness: { status: 'closed' as const, observed_at: '2025-01-15T12:00:00Z' },
};
const home = { id: 10, name: 'Local Sintético' };
const away = { id: 11, name: 'Visita Sintética' };

export const revision: Schemas['Revision'] = {
  revision_no: 1,
  kickoff_at: '2024-08-18T01:30:00Z',
  status: 'FT',
  round: 'Regular Season - 3',
  stage: 'regular_season',
  venue: { name: 'Estadio Sintético', city: null },
  score: { home: 2, away: 1 },
  extra_time: null,
  penalties: null,
  observed_at: '2025-01-15T12:00:00Z',
  available_at: '2025-01-15T12:00:00Z',
};

export const detail = (extra: Partial<Schemas['Revision']> = {}): Schemas['FixtureDetail'] => ({
  ...META,
  id: 5,
  league: { id: 1, name: 'Liga Sintética' },
  season: '2024',
  home,
  away,
  revision: { ...revision, ...extra },
  unavailable_reason: null,
});

export const prediction: Schemas['Prediction'] = {
  model_version: 'm1-synthetic',
  family: 'm1',
  is_champion: true,
  phase: 'pre_match',
  cutoff_at: '2024-08-18T00:30:00Z',
  kickoff_at: '2024-08-18T01:30:00Z',
  evaluation_split: 'test',
  probabilities: { home: 0.2514, draw: 0.2, away: 0.5486 },
  expected_goals: null,
  expected_goals_unavailable_reason: 'model_does_not_estimate_goals',
  joint_distribution: null,
  joint_distribution_unavailable_reason: 'model_does_not_estimate_goals',
  feature_version: 'pre_match-synthetic',
  warnings: ['imputed_features'],
  provenance: {
    block: 'test-2024-08',
    evaluation_sha256: 'a'.repeat(64),
    params_sha256: 'b'.repeat(64),
    from_registered_artifact: false,
  },
  published_at: '2025-03-01T12:00:00Z',
};

// 3x3 is enough: rows are home goals, columns away goals.
export const matrix = [
  [0.1, 0.05, 0.03],
  [0.2, 0.15, 0.07],
  [0.12, 0.0003, 0.02],
];

export const goalsPrediction = (version: string): Schemas['Prediction'] => ({
  ...prediction,
  model_version: version,
  family: version.slice(0, 2),
  is_champion: false,
  expected_goals: { home: 1.35, away: 0.92 },
  expected_goals_unavailable_reason: null,
  joint_distribution: { model_version: version, family: version.slice(0, 2), rho: -0.1, matrix, tail: 0.2597 },
  joint_distribution_unavailable_reason: null,
});

const model = (id: string, validation: number, test?: number): Schemas['Model'] => ({
  id,
  family: id.slice(0, 2),
  target: 'result_90',
  phase: 'pre_match',
  state: id.startsWith('m1') ? 'champion' : 'candidate',
  chosen_by_rule: false,
  feature_version: 'pre_match-synthetic',
  evaluation_sha256: 'a'.repeat(64),
  code_revision: 'synthetic',
  created_at: '2025-03-01T12:00:00Z',
  log_loss: [
    { split: 'validation', segment: 'all', metric: 'log_loss', value: validation, n: 10, low: null, high: null },
    ...(test === undefined
      ? []
      : [{ split: 'test', segment: 'all', metric: 'log_loss', value: test, n: 10, low: null, high: null }]),
  ],
});

export const models: Schemas['ModelCollection'] = {
  ...META,
  next_cursor: null,
  items: [
    model('m1-synthetic', 0.9, 0.9),
    // Lower on test, higher on validation: the choice must not look at test.
    model('m2-synthetic', 0.99, 0.5),
    model('m3-synthetic', 0.98, 0.99),
    // Best LogLoss but nothing published for the test season.
    model('m3-validation-only', 0.1),
  ],
};

export const injuries: Schemas['FixtureInjuries'] = {
  ...META,
  fixture_id: 5,
  availability: 'available',
  items: [
    { team: home, player: { id: 1, name: 'Jugador Inventado Uno' }, report_kind: 'Missing Fixture', reason: 'Synthetic reason' },
    { team: away, player: { id: 2, name: 'Jugador Inventado Dos' }, report_kind: 'Questionable', reason: 'Other reason' },
  ],
};

const event = (extra: Partial<Schemas['Event']>): Schemas['Event'] => ({
  sequence: 1,
  team: home,
  player: { id: 1, name: 'Jugador Inventado Uno' },
  related_player: null,
  related_role: null,
  type: 'Goal',
  detail: 'Normal Goal',
  elapsed: 10,
  extra: null,
  ...extra,
});

export const events: Schemas['FixtureEvents'] = {
  ...META,
  fixture_id: 5,
  availability: 'available',
  next_cursor: null,
  items: [
    event({ related_player: { id: 3, name: 'Jugador Inventado Tres' }, related_role: 'assist' }),
    event({
      sequence: 2, team: away, type: 'subst', detail: 'Substitution 1', elapsed: 45, extra: 2,
      related_player: { id: 4, name: 'Jugador Inventado Cuatro' }, related_role: 'player_in',
    }),
  ],
};

const stat = (team: Schemas['Ref'], code: string, value: number | null, unit = 'count') => ({
  team, code, value, unit,
});

export const statistics: Schemas['FixtureStatistics'] = {
  ...META,
  fixture_id: 5,
  availability: 'available',
  items: [
    stat(home, 'ball_possession', 58, 'percent'),
    stat(away, 'ball_possession', 42, 'percent'),
    stat(home, 'expected_goals', 1.8, 'goals'),
    stat(away, 'expected_goals', 0.4, 'goals'),
    stat(home, 'red_cards', 0),
    stat(away, 'red_cards', null),
    stat(home, 'total_shots', 12),
  ],
};

const predictions = (found: Schemas['Prediction'] | null, reason: string | null = null): Reply => ({
  body: { fixture_id: 5, prediction: found, unavailable_reason: reason },
});

export const noPrediction = (reason: string) => predictions(null, reason);

export function matchReplies(url: URL): Reply | undefined {
  switch (url.pathname) {
    case '/api/v1/fixtures/5':
      return { body: detail() };
    case '/api/v1/fixtures/5/predictions': {
      const version = url.searchParams.get('model_version');
      return predictions(version ? goalsPrediction(version) : prediction);
    }
    case '/api/v1/models':
      return { body: models };
    case '/api/v1/fixtures/5/injuries':
      return { body: injuries };
    case '/api/v1/fixtures/5/events':
      return { body: events };
    case '/api/v1/fixtures/5/statistics':
      return { body: statistics };
  }
}
