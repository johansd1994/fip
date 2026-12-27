import { Link, useLocation } from 'react-router';
import { Empty, ErrorState, Loading, Provenance } from '../../components/states';
import { ApiError, type Schemas } from '../../lib/api';
import {
  formatDateTime,
  initials,
  isAwarded,
  isFinished,
  roundLabel,
  statusLabel,
} from '../../lib/format';
import type { Filters } from './filters';
import { useFixtures } from './queries';

// The score shown is always the 90-minute one; say so where the match went on.
const WENT_ON = new Set(['AET', 'PEN']);

function Side({ team, goals }: { team: Schemas['Ref']; goals: number | undefined }) {
  return (
    <span className="side">
      <span className="badge" aria-hidden="true">
        {initials(team.name)}
      </span>
      <span>{team.name}</span>
      <b>{goals ?? '–'}</b>
    </span>
  );
}

function Row({ match, list }: { match: Schemas['Fixture']; list: string }) {
  const { home, away, score } = match;
  const awarded = Boolean(score) && isAwarded(match.status);
  const provisional = Boolean(score) && !awarded && !isFinished(match.status);
  const note = awarded
    ? ', resultado adjudicado, no jugado a 90 minutos'
    : provisional
      ? ', marcador provisional'
      : '';
  const label = score
    ? `${home.name} ${score.home}, ${away.name} ${score.away}${note}`
    : `${home.name} contra ${away.name}, sin marcador`;
  return (
    <tr>
      <td>{formatDateTime(match.kickoff_at)}</td>
      <td>
        <Link to={`/fixtures/${match.id}`} state={{ list }} aria-label={label}>
          <Side team={home} goals={score?.home} />
          <Side team={away} goals={score?.away} />
        </Link>
      </td>
      <td>
        {statusLabel(match.status)}
        {provisional && <span className="meta">Marcador provisional</span>}
        {awarded && <span className="meta">Adjudicado, no jugado a 90 minutos</span>}
        {WENT_ON.has(match.status) && <span className="meta">Marcador a los 90 minutos</span>}
        <span className="meta">
          {match.league.name} · {roundLabel(match.round)}
        </span>
      </td>
    </tr>
  );
}

export function MatchList(props: { leagueId: number | null; query: Filters['query'] }) {
  const fixtures = useFixtures(props.leagueId, props.query);
  const { search } = useLocation(); // The match page links back with it.
  const { data, error } = fixtures;
  if (!data) {
    if (!error) return <Loading label="Cargando partidos…" />;
    return <ErrorState error={error} onRetry={() => void fixtures.refetch()} />;
  }
  const rows = data.pages.flatMap((page) => page.items);
  const [first] = data.pages;
  // A refused cursor cannot be asked for again: read from the start instead.
  const restart = error instanceof ApiError && error.code === 'invalid_cursor';
  return (
    <>
      {rows.length === 0 ? (
        <Empty>No hay partidos con estos filtros.</Empty>
      ) : (
        <div className="scroll">
          <table className="list" aria-label="Partidos">
            <thead>
              <tr>
                <th scope="col">Inicio</th>
                <th scope="col">Partido y marcador</th>
                <th scope="col">Estado</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((match) => (
                <Row key={match.id} match={match} list={search} />
              ))}
            </tbody>
          </table>
        </div>
      )}
      {error && (
        <ErrorState
          error={error}
          onRetry={() =>
            void (fixtures.isFetchNextPageError && !restart
              ? fixtures.fetchNextPage()
              : fixtures.refetch())
          }
        />
      )}
      {!error && fixtures.hasNextPage && (
        <button
          type="button"
          disabled={fixtures.isFetchingNextPage}
          onClick={() => void fixtures.fetchNextPage()}
        >
          {fixtures.isFetchingNextPage ? 'Cargando…' : 'Cargar más partidos'}
        </button>
      )}
      <Provenance source={first.source} asOf={first.as_of} freshness={first.freshness} />
    </>
  );
}
