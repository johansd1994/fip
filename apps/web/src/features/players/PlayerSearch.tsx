import { Link, useSearchParams } from 'react-router';
import { Empty, ErrorState, Loading } from '../../components/states';
import type { Schemas } from '../../lib/api';
import { PlayerTeams } from './PlayerTeams';
import { MIN_SEARCH, usePlayers } from './queries';

function summary(player: Schemas['Player']): string {
  const n = player.statistics_matches;
  return [
    `n.º ${player.id}`,
    n ? `Estadísticas en ${n} ${n === 1 ? 'partido' : 'partidos'}` : 'Sin estadísticas recopiladas',
  ].join(' · ');
}

export function PlayerResults({ search }: { search: string }) {
  const players = usePlayers(search);
  const [current] = useSearchParams();
  if (search.length < MIN_SEARCH) return null;
  const { data, error } = players;
  if (!data) {
    if (!error) return <Loading label="Buscando jugadores…" />;
    return <ErrorState error={error} onRetry={() => void players.refetch()} />;
  }
  const items = data.pages.flatMap((page) => page.items);
  const link = (id: number) => {
    const next = new URLSearchParams(current);
    next.set('player', String(id));
    return `?${next}`;
  };
  return (
    <>
      {items.length === 0 ? (
        <Empty>Ningún jugador coincide con la búsqueda.</Empty>
      ) : (
        <ul className="results" aria-label="Jugadores encontrados">
          {items.map((player) => (
            <li key={player.id}>
              <Link
                to={link(player.id)}
                aria-current={current.get('player') === String(player.id) ? 'true' : undefined}
              >
                {player.name}
              </Link>
              <span className="meta">{summary(player)}</span>
              <PlayerTeams current={player.current_team} previous={player.previous_teams} />
            </li>
          ))}
        </ul>
      )}
      {error && (
        <ErrorState
          error={error}
          onRetry={() =>
            void (players.isFetchNextPageError ? players.fetchNextPage() : players.refetch())
          }
        />
      )}
      {!error && players.hasNextPage && (
        <button
          type="button"
          disabled={players.isFetchingNextPage}
          onClick={() => void players.fetchNextPage()}
        >
          {players.isFetchingNextPage ? 'Cargando…' : 'Cargar más jugadores'}
        </button>
      )}
    </>
  );
}
