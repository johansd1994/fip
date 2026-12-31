const REASONS: Record<string, string> = {
  competition_not_modelled:
    'Esta competición no tiene modelo: sólo se calculan las cinco ligas, no las copas.',
  not_computed: 'Todavía no se ha calculado la predicción de este partido.',
  kickoff_changed: 'La fecha del partido cambió después del cálculo: hay que calcularlo de nuevo.',
};

export const unavailableLabel = (reason: string | null) =>
  REASONS[reason ?? ''] ?? `Sin predicción (${reason}).`;

const WARNINGS: Record<string, string> = {
  stale_results:
    'Faltan resultados recientes de esta competición: la predicción puede no reflejar los últimos partidos.',
  low_history:
    'Uno de los equipos tiene menos de 20 partidos guardados: la estimación es menos fiable.',
  rho_clipped: 'El modelo de goles tuvo que limitar su ajuste de los marcadores bajos.',
  fallback_m0:
    'Faltaba historial para este partido: se usaron las frecuencias de la liga en lugar del modelo.',
};

export const upcomingWarning = (code: string) =>
  WARNINGS[code] ?? `Aviso del cálculo sin descripción (${code}).`;

// Each one names the cards: the winner prediction has warnings of its own.
const CARD_WARNINGS: Record<string, string> = {
  stale_sheets:
    'Tarjetas: la última planilla de un equipo es anterior a su último partido terminado; los titulares probables pueden haber cambiado.',
  no_sheet:
    'Tarjetas: un equipo no tiene planilla de liga, así que no hay titulares probables suyos.',
  low_history:
    'Tarjetas: un equipo tiene menos de 20 partidos de liga con tarjetas conocidas; el cálculo es menos fiable.',
  ligue1_inconclusive:
    'Tarjetas: en la Ligue 1 no fue concluyente que el cálculo por equipo mejore el promedio de la liga.',
};

export const cardWarning = (code: string) =>
  CARD_WARNINGS[code] ?? `Aviso de tarjetas sin descripción (${code}).`;
