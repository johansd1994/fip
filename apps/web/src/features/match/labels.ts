const FAMILIES: Record<string, string> = {
  m0: 'M0 · frecuencias',
  m1: 'M1 · Elo',
  m2: 'M2 · Poisson',
  m3: 'M3 · Dixon-Coles',
  m4: 'M4 · regresión logística',
  m5: 'M5 · XGBoost',
  m6: 'M6 · LightGBM',
};

export const familyLabel = (family: string) => FAMILIES[family] ?? family;

export const SPLITS: Record<string, string> = {
  validation: 'Validación',
  test: 'Prueba (test)',
};

export const NO_PREDICTION: Record<string, string> = {
  competition_not_modelled:
    'Esta competición no tiene modelo: sólo se evaluaron las cinco ligas, no las copas.',
  no_champion: 'No hay un modelo campeón registrado.',
  outside_published_period:
    'El partido está fuera del periodo con predicciones publicadas (temporadas 2023/24 y 2024/25).',
  not_published: 'No hay predicción publicada para este partido.',
};

export const noPrediction = (reason: string | null) =>
  NO_PREDICTION[reason ?? ''] ?? `Sin predicción (${reason}).`;

const WARNINGS: Record<string, string> = {
  imputed_features: 'Faltaban datos previos y se imputaron algunas variables.',
  missing_features: 'Faltaban datos previos en algunas variables.',
};

export const warningLabel = (code: string) => WARNINGS[code] ?? code;

// The provider writes these in English; only the ones it is known to send are translated.
const DETAILS: Record<string, string> = {
  'normal goal': 'Gol',
  'own goal': 'Gol en propia puerta',
  penalty: 'Gol de penal',
  'missed penalty': 'Penal fallado',
  'yellow card': 'Tarjeta amarilla',
  'red card': 'Tarjeta roja',
  'second yellow card': 'Segunda amarilla',
  'goal cancelled': 'Gol anulado',
  'penalty confirmed': 'Penal confirmado',
};

export function eventLabel(type: string, detail: string): string {
  const change = /^substitution (\d+)$/i.exec(detail);
  if (change) return `Cambio ${change[1]}`;
  const known = DETAILS[detail.toLowerCase()];
  if (type.toLowerCase() === 'var') return `VAR: ${known ?? detail}`;
  return known ?? `${type}: ${detail}`;
}

const INJURIES: Record<string, string> = {
  'Missing Fixture': 'Baja',
  Questionable: 'En duda',
};

export const injuryLabel = (kind: string) => INJURIES[kind] ?? kind;

// In the order they are read; a code not listed here goes last, under its own name.
export const STATISTICS: Record<string, string> = {
  ball_possession: 'Posesión',
  expected_goals: 'Goles esperados (xG)',
  total_shots: 'Tiros totales',
  shots_on_goal: 'Tiros a puerta',
  shots_off_goal: 'Tiros fuera',
  blocked_shots: 'Tiros bloqueados',
  shots_insidebox: 'Tiros dentro del área',
  shots_outsidebox: 'Tiros fuera del área',
  corner_kicks: 'Saques de esquina',
  offsides: 'Fueras de juego',
  fouls: 'Faltas',
  yellow_cards: 'Tarjetas amarillas',
  red_cards: 'Tarjetas rojas',
  goalkeeper_saves: 'Atajadas',
  total_passes: 'Pases',
  passes_accurate: 'Pases acertados',
  passes_pct: 'Acierto en el pase',
};
