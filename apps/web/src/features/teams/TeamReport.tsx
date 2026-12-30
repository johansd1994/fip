import { useId, type ReactNode } from 'react';
import { Link } from 'react-router';
import { NotCollected, Provenance } from '../../components/states';
import type { Schemas } from '../../lib/api';
import { formatDateTime, formatNumber } from '../../lib/format';
import { rolling, summarise, WINDOW, type Summary } from './summary';

type Match = Schemas['MatchMetrics'];
export type Names = (leagueId: number) => string;

const NO_MATCHES = 'Sin partidos';
const count = (value: number | null) => (value === null ? NO_MATCHES : formatNumber(value));

function Mean({ found, matches }: { found: Schemas['Average']; matches: number }) {
  return (
    <>
      {found.value !== null ? (
        formatNumber(found.value, 2)
      ) : matches ? (
        <NotCollected />
      ) : (
        NO_MATCHES
      )}
      <span className="line meta">n = {found.n}</span>
    </>
  );
}

export function Table(props: { label: string; heads: string[]; children: ReactNode; tall?: boolean }) {
  return (
    // Scrollable regions have to be reachable with the keyboard.
    <div
      className={props.tall ? 'scroll tall' : 'scroll'}
      tabIndex={props.tall ? 0 : undefined}
      role={props.tall ? 'group' : undefined}
      aria-label={props.tall ? `Tabla desplazable: ${props.label}` : undefined}
    >
      <table className="figures" aria-label={props.label}>
        <thead>
          <tr>
            {props.heads.map((head) => (
              <th key={head} scope="col">
                {head}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{props.children}</tbody>
      </table>
    </div>
  );
}

function Indicators({ name, matches }: { name: string; matches: Match[] }) {
  const columns = [
    matches,
    matches.filter((match) => match.is_home),
    matches.filter((match) => !match.is_home),
  ].map(summarise);
  const [total] = columns;
  const counts: [string, (found: Summary) => number | null][] = [
    ['Victorias', (found) => found.wins],
    ['Empates', (found) => found.draws],
    ['Derrotas', (found) => found.losses],
    ['Puntos', (found) => found.points],
  ];
  const goals: [string, (found: Summary) => number | null][] = [
    ['Goles a favor', (found) => found.goalsFor],
    ['Goles en contra', (found) => found.goalsAgainst],
  ];
  const means: [string, (found: Summary) => Schemas['Average']][] = [
    ['Goles a favor por partido', (found) => found.goalsForAvg],
    ['Goles en contra por partido', (found) => found.goalsAgainstAvg],
    ['Tiros por partido', (found) => found.shotsAvg],
    ['xG por partido', (found) => found.xgAvg],
  ];
  const row = (term: string, cell: (found: Summary) => ReactNode) => (
    <tr key={term}>
      <th scope="row">{term}</th>
      {columns.map((found, index) => (
        <td key={index}>{cell(found)}</td>
      ))}
    </tr>
  );
  const mean = (term: string, of: (found: Summary) => Schemas['Average']) =>
    row(term, (found) => <Mean found={of(found)} matches={found.matches} />);
  const partial = (what: string, n: number) =>
    n > 0 &&
    n < total.matches && (
      <p className="warning">
        Sólo {n} de {total.matches} partidos {n === 1 ? 'tiene' : 'tienen'} {what}: ese promedio no
        representa todo el periodo.
      </p>
    );
  return (
    <>
      <Table label={`Indicadores de ${name}`} heads={['Indicador', 'Total', 'Local', 'Visitante']}>
        {row('Partidos', (found) => formatNumber(found.matches))}
        {counts.map(([term, of]) => row(term, (found) => count(of(found))))}
        {mean('Puntos por partido', (found) => found.pointsAvg)}
        {goals.map(([term, of]) => row(term, (found) => count(of(found))))}
        {means.map(([term, of]) => mean(term, of))}
      </Table>
      {partial('tiros', total.shotsAvg.n)}
      {partial('xG', total.xgAvg.n)}
    </>
  );
}

function ByCompetition({ name, matches, league }: { name: string; matches: Match[]; league: Names }) {
  const ids = [...new Set(matches.map((match) => match.league_id))];
  if (ids.length < 2) return null;
  return (
    <>
      <p className="notice">
        Mezcla {ids.length} competiciones (liga y copas). Elige una en «Competición» para separarlas.
      </p>
      <Table
        label={`Por competición de ${name}`}
        heads={['Competición', 'Partidos', 'G-E-P', 'Puntos por partido']}
      >
        {ids.map((id) => {
          const found = summarise(matches.filter((match) => match.league_id === id));
          return (
            <tr key={id}>
              <th scope="row">{league(id)}</th>
              <td>{found.matches}</td>
              <td>
                {found.wins}-{found.draws}-{found.losses}
              </td>
              <td>
                <Mean found={found.pointsAvg} matches={found.matches} />
              </td>
            </tr>
          );
        })}
      </Table>
    </>
  );
}

export function TeamSummary(props: {
  data: Schemas['TeamMetrics'];
  matches: Match[];
  /** Whether a competition is chosen, which the stored counts do not know about. */
  filtered: boolean;
  league: Names;
}) {
  const heading = useId();
  const { data, matches, league } = props;
  const name = data.team.name;
  const missing = data.coverage.fixtures - data.coverage.with_metrics;
  return (
    <section aria-labelledby={heading}>
      <h2 id={heading}>{name}</h2>
      {matches.length === 0 ? (
        <p className="state">No hay partidos con métricas con estos filtros.</p>
      ) : (
        <>
          <Indicators name={name} matches={matches} />
          <ByCompetition name={name} matches={matches} league={league} />
          <p className="meta">Partidos terminados, a 90 minutos: victoria 3 puntos, empate 1.</p>
        </>
      )}
      {!props.filtered && missing > 0 && (
        <p className="meta">
          {missing === 1
            ? '1 partido guardado con estos filtros no tiene métricas'
            : `${missing} partidos guardados con estos filtros no tienen métricas`}{' '}
          (sin terminar o sin calcular) y no entra en las cifras.
        </p>
      )}
      <Provenance source={data.source} asOf={data.as_of} freshness={data.freshness} />
    </section>
  );
}

export function TeamMatches(props: { name: string; matches: Match[]; league: Names }) {
  const heading = useId();
  const means = rolling(props.matches);
  return (
    <section aria-labelledby={heading}>
      <h3 id={heading}>Partidos de {props.name}</h3>
      <Table
        tall
        label={`Partidos de ${props.name}`}
        heads={[
          'N.º',
          'Rival (abre el partido)',
          'Marcador',
          'Puntos',
          `Promedio de ${WINDOW}`,
          'Condición',
          'Inicio (Bogotá)',
          'Competición',
        ]}
      >
        {props.matches.map((match, index) => (
          <tr key={match.fixture_id}>
            <td>{index + 1}</td>
            <td>
              <Link className="inline" to={`/fixtures/${match.fixture_id}`}>
                {match.opponent.name}
              </Link>
            </td>
            <td>
              {match.goals_for} – {match.goals_against}
            </td>
            <td>{match.points}</td>
            <td>{means[index] === null ? `Menos de ${WINDOW}` : formatNumber(means[index], 2)}</td>
            <td>{match.is_home ? 'Local' : 'Visitante'}</td>
            <td>{formatDateTime(match.kickoff_at)}</td>
            <td>{props.league(match.league_id)}</td>
          </tr>
        ))}
      </Table>
    </section>
  );
}
