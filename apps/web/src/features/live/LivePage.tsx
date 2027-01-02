import { Link, useSearchParams } from 'react-router';
import { useTitle } from '../../app/useTitle';
import { Empty, Loaded } from '../../components/states';
import type { Schemas } from '../../lib/api';
import { formatDateTime, formatTime, sourceLabel } from '../../lib/format';
import { useAnnouncement } from './announce';
import { useLiveChannel } from './channel';
import { Chosen } from './Chosen';
import { connectionLabel, workerLabel } from './labels';
import { MatchSummary } from './MatchSummary';
import { useBoard } from './queries';

type Board = Schemas['LiveBoard'];
type Match = Schemas['LiveMatch'];

const GROUPS: [Match['phase'], string][] = [
  ['in_play', 'En juego'],
  ['interrupted', 'Interrumpidos'],
  ['unconfirmed', 'Sin confirmar'],
  ['scheduled', 'Por jugar'],
  ['finished', 'Terminados'],
  ['not_played', 'No jugados'],
];

function Status({ board, connection }: { board: Board; connection: string }) {
  const { worker, quota, as_of: seen } = board;
  const next = worker?.alive ? worker.next_poll_at : null;
  const every = worker?.alive && worker.interval_seconds;
  const rows: [string, string][] = [
    ['Conexión', connection],
    ['Seguimiento', workerLabel(worker)],
    ['Última observación', seen ? formatDateTime(seen) : 'Sin observaciones'],
    [
      'Próxima consulta',
      next
        ? `${formatTime(next)}${every ? ` · cada ${Math.round(every / 60)} min` : ''}`
        : 'Sin programar',
    ],
    ['Cuota en vivo (24 horas)', `${quota.used} de ${quota.limit} solicitudes usadas`],
  ];
  return (
    <section aria-label="Estado del seguimiento">
      {board.synthetic && (
        <p className="notice" role="note" aria-label="Datos sintéticos">
          Datos sintéticos: equipos, partidos y horas inventados por la repetición de prueba.
        </p>
      )}
      <dl className="facts">
        {rows.map(([term, value]) => (
          <div key={term}>
            <dt>{term}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {quota.blocked_until && (
        <p className="warning">
          Bloqueada por el proveedor hasta las {formatTime(quota.blocked_until)}.
        </p>
      )}
    </section>
  );
}

function MatchCard({ match, chosen }: { match: Match; chosen: boolean }) {
  const title = `vivo-${match.id}`;
  return (
    <article aria-labelledby={title}>
      <p className="meta">
        {match.league.name} · {formatTime(match.kickoff_at)}
      </p>
      <h3 id={title}>
        <Link to={`?match=${match.id}`} aria-current={chosen || undefined}>
          {match.home.name} contra {match.away.name}
        </Link>
      </h3>
      <MatchSummary match={match} />
    </article>
  );
}

function Matches({ board, chosen }: { board: Board; chosen: number | null }) {
  if (!board.items.length) {
    return <Empty>No hay partidos hoy en las competiciones seguidas.</Empty>;
  }
  return GROUPS.map(([phase, title]) => {
    const matches = board.items.filter((match) => match.phase === phase);
    if (!matches.length) return null;
    return (
      <section key={phase} aria-labelledby={`fase-${phase}`}>
        <h2 id={`fase-${phase}`}>{title}</h2>
        <ul className="upcoming">
          {matches.map((match) => (
            <li key={match.id}>
              <MatchCard match={match} chosen={match.id === chosen} />
            </li>
          ))}
        </ul>
      </section>
    );
  });
}

/** The match of the address, if it is one of those on the board. */
function Detail({ board, id }: { board: Board; id: number }) {
  const match = board.items.find((found) => found.id === id);
  if (match) return <Chosen match={match} />;
  return (
    <p className="state">
      El partido de esta dirección no está entre los de hoy. <Link to="/live">Cerrar</Link>
    </p>
  );
}

export function LivePage() {
  useTitle('En vivo');
  const board = useBoard();
  const [search] = useSearchParams();
  const asked = search.get('match');
  const chosen = asked === null ? null : Number(asked);
  const { connection, database } = useLiveChannel(board.data?.last_sequence);
  const announcement = useAnnouncement(board.data?.items, connection);
  return (
    <>
      <h1>En vivo</h1>
      <p>
        Partidos de hoy, en hora de Bogotá, con lo último que se observó. Se actualiza cada varios
        minutos: no es tiempo real.
      </p>
      <p className="hidden" aria-live="polite">
        {announcement}
      </p>
      <Loaded query={board} name="partidos en vivo">
        {(found) => (
          <>
            <Status board={found} connection={connectionLabel(connection, database)} />
            {chosen !== null && <Detail board={found} id={chosen} />}
            <Matches board={found} chosen={chosen} />
            {found.source.length > 0 && (
              <p className="meta">Fuente: {sourceLabel(found.source)}</p>
            )}
          </>
        )}
      </Loaded>
    </>
  );
}
