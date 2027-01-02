// Colombia has no daylight saving time, so its offset is a constant.
const OFFSET = '-05:00';
const ZONE = 'America/Bogota';

const dateTime = new Intl.DateTimeFormat('es-CO', {
  timeZone: ZONE,
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});

export const formatDateTime = (instant: string) => dateTime.format(new Date(instant));

const day = new Intl.DateTimeFormat('es-CO', {
  timeZone: ZONE,
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
});

export const formatDate = (instant: string) => day.format(new Date(instant));

const clock = new Intl.DateTimeFormat('es-CO', {
  timeZone: ZONE,
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});
const longDay = new Intl.DateTimeFormat('es-CO', {
  timeZone: ZONE,
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
});

export const formatTime = (instant: string) => clock.format(new Date(instant));

/** The Bogota day of an instant: from 19:00 there, UTC is already on the next one. */
export const bogotaDay = (instant: string) =>
  new Date(Date.parse(instant) - 5 * 3_600_000).toISOString().slice(0, 10);

export function formatDay(instant: string): string {
  const text = longDay.format(new Date(instant));
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export const formatNumber = (value: number, digits = 0) =>
  new Intl.NumberFormat('es-CO', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    useGrouping: true, // es-CO would not group four digits
  }).format(value);

/** A share of 1. A small chance is not written as none. */
export function formatPercent(value: number, digits = 1): string {
  const least = 10 ** -digits;
  if (value > 0 && value * 100 < least / 2) return `<${formatNumber(least, digits)} %`;
  return `${formatNumber(value * 100, digits)} %`;
}

function instant(day: string, time: string): string | null {
  if (!/^(19|2[01])\d\d-\d\d-\d\d$/.test(day)) return null;
  // The round trip rejects days the month does not have.
  const utc = new Date(`${day}T00:00:00Z`);
  if (Number.isNaN(utc.getTime()) || !utc.toISOString().startsWith(day)) return null;
  return new Date(`${day}T${time}${OFFSET}`).toISOString();
}

/** First and last instant of a Bogota day; the API includes both ends. */
export const dayStart = (day: string) => instant(day, '00:00:00.000');
export const dayEnd = (day: string) => instant(day, '23:59:59.999');

export const seasonLabel = (season: string) =>
  /^\d{4}$/.test(season)
    ? `${season}/${String((Number(season) + 1) % 100).padStart(2, '0')}`
    : season;

/**
 * A season "Y" runs from 1 July Y to 30 June Y+1, in Bogota days. Remaining scheduled
 * matches say nothing: between rounds a cup may have none stored.
 */
export function seasonInProgress(season: string, now = new Date()): boolean {
  if (!/^\d{4}$/.test(season)) return false;
  const start = dayStart(`${season}-07-01`);
  const end = dayEnd(`${Number(season) + 1}-06-30`);
  const at = now.toISOString();
  return start !== null && end !== null && at >= start && at <= end;
}

export const seasonName = (season: string, now = new Date()) =>
  seasonInProgress(season, now) ? `${seasonLabel(season)} · En curso` : seasonLabel(season);

const STATUS: Record<string, string> = {
  TBD: 'Fecha por definir',
  NS: 'No disputado',
  '1H': 'En juego',
  HT: 'En juego',
  '2H': 'En juego',
  ET: 'En juego',
  BT: 'En juego',
  P: 'En juego',
  LIVE: 'En juego',
  INT: 'Interrumpido',
  SUSP: 'Suspendido',
  FT: 'Finalizado',
  AET: 'Finalizado tras prórroga',
  PEN: 'Definido por penales',
  PST: 'Aplazado',
  CANC: 'Cancelado',
  ABD: 'Abandonado',
  AWD: 'Resultado adjudicado',
  WO: 'Victoria por incomparecencia',
};

// Full time, after extra time and on penalties: the only scores that are final.
const FINISHED = new Set(['FT', 'AET', 'PEN']);
export const isFinished = (status: string) => FINISHED.has(status);

// Settled off the pitch: a score that will not change, and was not played out.
const AWARDED = new Set(['AWD', 'WO']);
export const isAwarded = (status: string) => AWARDED.has(status);

export const statusLabel = (code: string) => STATUS[code] ?? code;

export const roundLabel = (round: string) => round.replace(/^Regular Season - (\d+)$/, 'Jornada $1');

export function initials(name: string): string {
  const words = name.split(/\s+/).filter(Boolean);
  const letters = words.length > 1 ? words.map((word) => word[0]) : [...name.slice(0, 2)];
  return letters.slice(0, 3).join('').toUpperCase();
}

const SOURCES: Record<string, string> = {
  api_football: 'API-Football',
  eleven_footy: '11footy',
  open_matchday: 'Open Matchday',
  statsbomb_open: 'StatsBomb Open Data',
  synthetic_replay: 'Repetición sintética',
};

export const sourceLabel = (sources: string[]) =>
  sources.map((source) => SOURCES[source] ?? source).join(', ') || 'sin fuente';
