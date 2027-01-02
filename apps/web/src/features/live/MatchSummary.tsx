import type { Schemas } from '../../lib/api';
import { formatPercent } from '../../lib/format';
import { familyLabel } from '../match/labels';
import {
  CORRECTED,
  momentLabel,
  reasonLabel,
  REGRESSED,
  sentOffLabel,
  shownScore,
} from './labels';

type Match = Schemas['LiveMatch'];
type Score = Schemas['Pair'] | null | undefined;

const SIDES = ['home', 'away'] as const;

function Scoreboard({ match, score }: { match: Match; score: Score }) {
  const red = match.live?.red_cards;
  return (
    <ul className="scoreboard" aria-label="Marcador">
      {SIDES.map((side) => (
        <li key={side}>
          <span>{match[side].name}</span>
          {red && <span className={red[side] ? 'warning' : 'meta'}>{sentOffLabel(red[side])}</span>}
          {score ? (
            <b>{score[side]}</b>
          ) : (
            <b>
              <span aria-hidden="true">–</span>
              <span className="hidden">sin dato</span>
            </b>
          )}
        </li>
      ))}
    </ul>
  );
}

/** The one the goals model published before the match, which the in-play one starts from. */
function before(pre: Schemas['UpcomingPrediction'] | null) {
  return pre && (pre.goals_model ?? pre.champion);
}

function Probabilities({ match }: { match: Match }) {
  const { home, away, prediction, phase, stale } = match;
  const pre = before(match.pre_match);
  const columns = [
    prediction && {
      name: phase === 'in_play' && !stale ? 'En vivo' : 'Última en vivo',
      values: prediction.probabilities,
    },
    pre && { name: 'Antes', values: pre.probabilities },
  ].filter((column) => !!column);
  if (!columns.length) return null;
  const rows = [
    ['home', `Gana ${home.name}`],
    ['draw', 'Empate'],
    ['away', `Gana ${away.name}`],
  ] as const;
  return (
    <table className="figures odds">
      <caption>
        Probabilidades a 90 minutos
        {pre && <>. «Antes»: pronóstico previo, {familyLabel(pre.family)}</>}
      </caption>
      <thead>
        <tr>
          <th scope="col">Resultado</th>
          {columns.map((column) => (
            <th key={column.name} scope="col">
              {column.name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map(([key, label]) => (
          <tr key={key}>
            <th scope="row">{label}</th>
            {columns.map((column) => (
              <td key={column.name}>{formatPercent(column.values[key])}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** One match as last observed: the same in the list and when it is the chosen one. */
export function MatchSummary({ match }: { match: Match }) {
  const { live, result, phase, stale, prediction } = match;
  const confirmed = phase === 'finished' ? result : null;
  const extra = confirmed && live?.score;
  return (
    <>
      <p className="moment">{momentLabel(match)}</p>
      <Scoreboard match={match} score={shownScore(match)} />
      {live && !live.red_cards && <p className="meta">Expulsados: sin dato.</p>}
      {confirmed && <p className="meta">Resultado a los 90 minutos.</p>}
      {extra && (extra.home !== confirmed.home || extra.away !== confirmed.away) && (
        <p className="meta">
          Último marcador en vivo: {extra.home} – {extra.away}
        </p>
      )}
      {live?.corrected && <p className="warning">{CORRECTED}</p>}
      {live?.minute_regressed && <p className="warning">{REGRESSED}</p>}
      {stale && (
        <p className="warning">
          {live
            ? 'Atrasado: no hay una observación reciente.'
            : 'Atrasado: debería haber empezado y no se ha observado.'}
        </p>
      )}
      {!prediction && <p className="missing">{reasonLabel(match.unavailable_reason)}</p>}
      <Probabilities match={match} />
    </>
  );
}
