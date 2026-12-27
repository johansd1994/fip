// Synthetic model versions and calibration. Invented ids and figures only.
import type { Schemas } from '../lib/api';
import type { Reply } from './payloads.ts';

const META = {
  as_of: '2025-01-15T12:00:00Z',
  source: ['api_football'],
  freshness: { status: 'closed' as const, observed_at: '2025-01-15T12:00:00Z' },
};

type Metric = Schemas['Metric'];

export const metric = (
  split: string,
  segment: string,
  name: string,
  value: number | null,
  n: number,
  low: number | null = null,
  high: number | null = null,
): Metric => ({ split, segment, metric: name, value, n, low, high });

const loss = (split: string, value: number, low: number, high: number) =>
  metric(split, 'all', 'log_loss', value, 1000, low, high);

export function version(
  id: string,
  family: string,
  log_loss: Metric[],
  extra: Partial<Schemas['Model']> = {},
): Schemas['Model'] {
  return {
    id,
    family,
    target: 'result_90',
    phase: 'pre_match',
    state: 'candidate',
    chosen_by_rule: false,
    feature_version: 'pre_match-9',
    evaluation_sha256: 'e'.repeat(64),
    code_revision: 'c'.repeat(40),
    created_at: '2025-01-10T12:00:00Z',
    log_loss,
    ...extra,
  };
}

// On test M0 is far from the champion and M2 overlaps it, with a lower value.
export const champion = version(
  'm1-x',
  'm1',
  [loss('validation', 0.98, 0.96, 1.0), loss('test', 0.99, 0.97, 1.01)],
  { state: 'champion', chosen_by_rule: true },
);
export const baseline = version('m0-x', 'm0', [
  loss('validation', 1.07, 1.06, 1.08),
  loss('test', 1.08, 1.07, 1.09),
]);
export const rival = version('m2-x', 'm2', [
  loss('validation', 0.981, 0.961, 1.001),
  loss('test', 0.985, 0.965, 1.005),
]);
export const unsealed = version('m1-old', 'm1', [loss('validation', 0.982, 0.962, 1.002)]);

const stored: Record<string, Metric[]> = {
  'm0-x': [
    ...baseline.log_loss,
    metric('test', '39', 'log_loss', 1.0834, 380, 1.0579, 1.1088),
    metric('test', 'all', 'brier', 0.6535, 1000, 0.6458, 0.6609),
    metric('test', 'all', 'goals_mae', 0.9813, 2000, 0.9569, 1.0074),
  ],
  'm1-x': [
    ...champion.log_loss,
    metric('test', '39', 'log_loss', 0.9808, 380, 0.9219, 1.0334),
    metric('test', 'all', 'brier', 0.589, 1000, 0.5731, 0.6043),
  ],
  'm2-x': [...rival.log_loss, metric('test', '39', 'log_loss', null, 0)],
  'm1-old': unsealed.log_loss,
};

const emptyBin = (index: number): Schemas['CalibrationBin'] => ({
  lower: index / 10,
  upper: (index + 1) / 10,
  n: 0,
  mean_predicted: null,
  observed_frequency: null,
});

function bins(filled: Record<number, [n: number, predicted: number, observed: number]>) {
  return Array.from({ length: 10 }, (_, index) => {
    const found = filled[index];
    if (!found) return emptyBin(index);
    const [n, mean_predicted, observed_frequency] = found;
    return { ...emptyBin(index), n, mean_predicted, observed_frequency };
  });
}

export function calibration(
  id: string,
  family: string,
  split: 'validation' | 'test',
): Schemas['ModelCalibration'] {
  return {
    ...META,
    model_version: id,
    family,
    split,
    availability: 'available',
    calibrated: false,
    predictions: {
      published: 1012,
      scored: 1000,
      awarded: 2,
      not_finished: 3,
      without_result: 0,
      superseded: 7,
    },
    outcomes: [
      { outcome: 'home', bins: bins({ 2: [991, 0.25, 0.3], 9: [9, 0.95, 1] }) },
      { outcome: 'draw', bins: bins({ 3: [1000, 0.31, 0.27] }) },
      { outcome: 'away', bins: bins({ 0: [1000, 0.05, 0.04] }) },
    ],
  };
}

export function modelReplies(url: URL): Reply | undefined {
  if (url.pathname === '/api/v1/models') {
    const items = [baseline, unsealed, champion, rival];
    return { body: { ...META, items, next_cursor: null } };
  }
  const found = /^\/api\/v1\/models\/([^/]+)\/(metrics|calibration)$/.exec(url.pathname);
  if (!found) return;
  const [, id, what] = found;
  const model = [baseline, unsealed, champion, rival].find((one) => one.id === id)!;
  if (what === 'metrics') return { body: { model, metrics: stored[id] } };
  const split = url.searchParams.get('split') as 'validation' | 'test';
  return { body: calibration(id, model.family, split) };
}
