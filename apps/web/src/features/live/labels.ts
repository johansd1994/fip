import type { Schemas } from '../../lib/api';
import { formatTime, statusLabel } from '../../lib/format';

type Match = Schemas['LiveMatch'];

const PERIODS: Record<string, string> = {
  '1H': 'Primer tiempo',
  HT: 'Descanso',
  '2H': 'Segundo tiempo',
  ET: 'Prórroga',
  BT: 'Descanso de la prórroga',
  P: 'Penales',
};

export const periodLabel = (status: string) => PERIODS[status] ?? statusLabel(status);

/** The confirmed result of a finished match; otherwise the last one observed. */
export const shownScore = ({ phase, result, live }: Match) =>
  (phase === 'finished' ? result : null) ?? live?.score ?? null;

/** The minute is the one observed: it never moves by itself. */
export const minuteLabel = (minute: number | null, added: number | null) =>
  minute === null ? 'minuto sin dato' : `min ${minute}${added ? `+${added}` : ''}`;

/** What is happening and when that was seen, in one line. */
export function momentLabel({ phase, status, live, kickoff_at }: Match): string {
  const seen = live ? `visto ${formatTime(live.observed_at)}` : null;
  const kickoff = formatTime(kickoff_at);
  const parts = (...found: (string | null)[]) => found.filter(Boolean).join(' · ');
  if (phase === 'scheduled') return `Por jugar · ${kickoff}`;
  if (phase === 'not_played') return statusLabel(status);
  // The newest status may still be a period when the calendar already says it ended.
  if (phase === 'finished') {
    return parts(['AET', 'PEN'].includes(status) ? statusLabel(status) : 'Finalizado', seen);
  }
  const moment = live && parts(periodLabel(live.status), minuteLabel(live.minute, live.added_time));
  if (phase === 'unconfirmed') {
    return parts('Sin confirmar', moment ?? `inicio ${kickoff}`, seen);
  }
  return parts(moment ?? periodLabel(status), seen);
}

// The API gives a code for each case (LiveMatch.unavailable_reason).
const REASONS: Record<string, string> = {
  not_observed: 'todavía no se ha visto en vivo.',
  not_computed: 'todavía no se ha calculado la de este estado.',
  cup_match: 'las copas no tienen modelo.',
  status_not_in_play: 'sólo se calcula en el primer tiempo, el descanso y el segundo tiempo.',
  minute_regressed: 'el proveedor informó un minuto anterior al ya visto.',
  no_pre_match_forecast: 'no hay un pronóstico publicado antes del inicio.',
  unknown_minute: 'minuto desconocido.',
  minute_90_or_later: 'desde el minuto 90 no se sabe cuánto descuento queda.',
  unknown_score: 'marcador desconocido.',
  unknown_cards: 'no se sabe si hubo expulsiones, y el cálculo necesita ese dato.',
};

export const reasonLabel = (reason: string | null) =>
  `Sin predicción en vivo: ${REASONS[reason ?? ''] ?? `motivo sin descripción (${reason}).`}`;

export const sentOffLabel = (count: number) =>
  count === 0 ? 'Sin expulsados' : `${count} ${count === 1 ? 'expulsado' : 'expulsados'}`;

export const CORRECTED = 'Marcador corregido: se anuló un gol.';
export const REGRESSED = 'El minuto informado retrocedió.';

const CONNECTIONS = {
  connecting: 'Conectando…',
  connected: 'Conectado: los cambios llegan solos.',
  reconnecting: 'Reconectando. Mientras tanto, consulta local cada 30 segundos.',
  polling: 'Sin conexión en vivo: consulta local cada 30 segundos y nuevos intentos de conexión.',
};

export const connectionLabel = (connection: keyof typeof CONNECTIONS, database: boolean) =>
  connection === 'connected' && !database
    ? 'Conectado, pero la API no puede leer la base de datos.'
    : CONNECTIONS[connection];

export function workerLabel(worker: Schemas['LiveWorker'] | null): string {
  if (!worker) return 'Apagado: nunca se ha ejecutado.';
  const { state, alive, error_code: error } = worker;
  if (state === 'stopped') {
    return error ? `Apagado: se detuvo por un error (${error}).` : 'Apagado.';
  }
  if (!alive) return `Apagado: sin señales desde las ${formatTime(worker.heartbeat_at)}.`;
  if (state === 'no_quota') return 'Sin cuota: espera a que se libere.';
  if (state === 'paused') {
    return error
      ? `En pausa: reintenta tras un fallo (${error}).`
      : 'En pausa: sin partidos que seguir ahora.';
  }
  return 'Activo.';
}
