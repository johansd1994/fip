import { useEffect, useState } from 'react';
import type { Schemas } from '../../lib/api';
import { formatDateTime, formatNumber, formatPercent } from '../../lib/format';
import { familyLabel } from '../match/labels';
import { upcomingWarning } from './labels';

type Found = Schemas['UpcomingPrediction'];
type Goals = Schemas['GoalsNumbers'];
type Teams = { home: Schemas['Ref']; away: Schemas['Ref'] };

/** A prediction stays on screen after kick-off, so it has to stop looking like a forecast. */
const hasStarted = (kickoff: string | undefined) =>
  kickoff !== undefined && Date.parse(kickoff) <= Date.now();

const LONGEST_TIMEOUT = 2 ** 31 - 1; // A longer one would fire at once.

export function useHasStarted(kickoff: string | undefined) {
  const [, render] = useState(0);
  useEffect(() => {
    const wait = Date.parse(kickoff ?? '') - Date.now();
    if (!(wait > 0 && wait <= LONGEST_TIMEOUT)) return;
    const timer = setTimeout(() => render((times) => times + 1), wait + 50);
    return () => clearTimeout(timer);
  }, [kickoff]);
  return hasStarted(kickoff);
}

/** `what` names what was computed, so it is clear what the start leaves behind. */
export function StartedNotice({ what }: { what: string }) {
  return <p className="notice">Este partido ya empezó. {what} antes del inicio.</p>;
}

export function Caveat() {
  return (
    <p className="meta">
      Son probabilidades, no certezas: el favorito gana cerca de la mitad de las veces. El ganador y
      los goles no usan lesiones ni alineaciones; las tarjetas usan el once de la última planilla
      conocida de cada equipo.
    </p>
  );
}

function Notices({ found }: { found: Found }) {
  const notices = [
    !found.clear_favourite &&
      'Sin favorito claro: las dos opciones más probables están a menos de 10 puntos.',
    found.models_agree === false &&
      'Los modelos no coinciden: el de ganador y el de goles favorecen a equipos distintos.',
    ...found.warnings.map(upcomingWarning),
  ].filter((notice) => typeof notice === 'string');
  return notices.map((notice) => (
    <p key={notice} className="warning">
      {notice}
    </p>
  ));
}

function Outcomes({ home, away, found }: Teams & { found: Found }) {
  const { probabilities } = found.champion;
  const rows = [
    [`Gana ${home.name}`, probabilities.home],
    ['Empate', probabilities.draw],
    [`Gana ${away.name}`, probabilities.away],
  ] as const;
  return (
    <ul
      className="outcomes"
      aria-label={`Probabilidades a 90 minutos de ${home.name} contra ${away.name}`}
    >
      {rows.map(([label, value]) => (
        <li key={label}>
          <span>{label}</span>
          <b>{formatPercent(value)}</b>
          <span className="bar" aria-hidden="true">
            <span style={{ width: `${value * 100}%` }} />
          </span>
        </li>
      ))}
    </ul>
  );
}

function GoalFigures({ home, away, goals }: Teams & { goals: Goals | null }) {
  if (!goals) return <p className="missing">Sin goles ni marcadores estimados.</p>;
  const { expected_goals: expected, likeliest_scores: scores, over_2_5: over } = goals;
  const rows: [string, string | undefined][] = [
    [
      'Goles esperados',
      expected
        ? `${home.name} ${formatNumber(expected.home, 2)} · ${away.name} ${formatNumber(expected.away, 2)}`
        : undefined,
    ],
    [
      'Marcadores más probables (local – visitante)',
      scores
        ?.map((score) => `${score.home} – ${score.away} (${formatPercent(score.probability)})`)
        .join(' · '),
    ],
    ['Más de 2,5 goles (3 o más)', over === null ? undefined : formatPercent(over)],
  ];
  return (
    <dl className="estimates">
      {rows.map(([term, value]) => (
        <div key={term}>
          <dt>{term}</dt>
          <dd>{value || <span className="missing">Sin dato</span>}</dd>
        </div>
      ))}
    </dl>
  );
}

function Origin({ found }: { found: Found }) {
  const { champion, goals_model: goals, trained_through: last } = found;
  return (
    <p className="meta">
      Ganador: {familyLabel(champion.family)}
      {goals && <> · Goles y marcadores: {familyLabel(goals.family)}</>} · Calculada el{' '}
      {formatDateTime(found.computed_at)} ·{' '}
      {last
        ? `Último resultado usado: partido del ${formatDateTime(last)}`
        : 'Sin resultados de esta competición'}{' '}
      (hora de Bogotá)
    </p>
  );
}

/** One upcoming prediction, the same in the list and on the match page. */
export function Forecast(props: Teams & { kickoff: string | undefined; found: Found }) {
  const { home, away, found } = props;
  const started = useHasStarted(props.kickoff);
  return (
    <>
      {started && <StartedNotice what="Esta predicción se calculó" />}
      <Notices found={found} />
      <Outcomes home={home} away={away} found={found} />
      <GoalFigures home={home} away={away} goals={found.goals_model} />
      <Origin found={found} />
    </>
  );
}
