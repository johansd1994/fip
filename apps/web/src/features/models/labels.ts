import type { Schemas } from '../../lib/api';
import { formatNumber } from '../../lib/format';
import { familyLabel } from '../match/labels';

export type Model = Schemas['Model'];
export type Metric = Schemas['Metric'];

export const SPLIT_NAMES: Record<string, string> = {
  validation: 'Validación (2023/24)',
  test: 'Test (2024/25)',
};

export const STATES: Record<string, string> = {
  champion: 'Campeón',
  candidate: 'Candidato',
  retired: 'Retirado',
};

const GOALS = 'Sólo lo tienen los modelos que estiman goles; n cuenta goles de un equipo: dos por partido.';
const CALIBRATED =
  'tras ajustar las probabilidades con datos previos (temperatura). Es secundaria: lo publicado va sin calibrar. Menor es mejor.';

// In the order they are offered.
export const METRICS: Record<string, { name: string; meaning: string }> = {
  log_loss: {
    name: 'LogLoss',
    meaning: 'LogLoss: penaliza dar poca probabilidad a lo que ocurrió. Menor es mejor.',
  },
  brier: {
    name: 'Brier',
    meaning:
      'Brier: error al cuadrado de las tres probabilidades frente a lo ocurrido. Menor es mejor.',
  },
  log_loss_calibrated: { name: 'LogLoss calibrado', meaning: `LogLoss ${CALIBRATED}` },
  brier_calibrated: { name: 'Brier calibrado', meaning: `Brier ${CALIBRATED}` },
  goals_mae: {
    name: 'Goles: error medio (MAE)',
    meaning: `Error medio entre goles esperados y marcados. Menor es mejor. ${GOALS}`,
  },
  goals_rmse: {
    name: 'Goles: RMSE',
    meaning: `Como el error medio, pero penaliza más los fallos grandes. Menor es mejor. ${GOALS}`,
  },
  goals_deviance: {
    name: 'Goles: desviación de Poisson',
    meaning: `Desajuste entre los goles marcados y los esperados. Menor es mejor. ${GOALS}`,
  },
};

export const metricName = (metric: string) => METRICS[metric]?.name ?? metric;

// The provider's league ids of the cohort: the metrics are stored under them.
const LEAGUES: Record<string, string> = {
  '39': 'Premier League',
  '140': 'La Liga',
  '135': 'Serie A',
  '61': 'Ligue 1',
  '78': 'Bundesliga',
};

export const segmentName = (segment: string) => {
  if (segment === 'all') return 'Todas las ligas';
  if (segment === 'new_teams') return 'Con equipo nuevo en la liga';
  return LEAGUES[segment] ?? `Liga ${segment}`;
};

/** The family name alone for the version that stands for it, with the id otherwise. */
export function modelName(model: Model, compared: Model[]): string {
  const alone =
    compared.includes(model) &&
    compared.filter((other) => other.family === model.family).length === 1;
  return familyLabel(model.family) + (alone ? '' : ` (${model.id})`);
}

export const score = (value: number) => formatNumber(value, 4);

export function intervalText(found: Metric | undefined): string {
  if (!found || found.low === null || found.high === null) return 'Sin intervalo';
  return `[${score(found.low)}; ${score(found.high)}]`;
}

/** Whether two 95 % intervals share any value. Null when either has none. */
export function overlap(a: Metric | undefined, b: Metric | undefined): boolean | null {
  if (a?.low == null || a.high == null || b?.low == null || b.high == null) return null;
  return a.low <= b.high && b.low <= a.high;
}
