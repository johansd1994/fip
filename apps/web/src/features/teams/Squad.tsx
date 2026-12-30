import { useId } from 'react';
import { Link } from 'react-router';
import { Empty, Loaded, NotCollected, Provenance } from '../../components/states';
import { ApiError, type Schemas } from '../../lib/api';
import { formatDate, formatNumber, seasonLabel } from '../../lib/format';
import { useTeamSquad } from './queries';
import { Table } from './TeamReport';

type SquadPlayer = Schemas['SquadPlayer'];

const POSITIONS: Record<NonNullable<SquadPlayer['position']>, string> = {
  goalkeeper: 'Portero',
  defender: 'Defensa',
  midfielder: 'Centrocampista',
  forward: 'Delantero',
};

const unknown = <NotCollected label="Sin dato" />;

function Players({ label, items }: { label: string; items: SquadPlayer[] }) {
  return (
    <Table
      tall
      label={label}
      heads={['Jugador', 'Posición', 'Dorsal', 'Última planilla', 'Partidos con estadísticas', 'Minutos']}
    >
      {items.map((item) => (
        <tr key={item.player.id}>
          <th scope="row">
            <Link className="inline" to={`/players?player=${item.player.id}`}>
              {item.player.name}
            </Link>
          </th>
          <td>{item.position ? POSITIONS[item.position] : unknown}</td>
          <td>{item.shirt_number ?? unknown}</td>
          <td>{formatDate(item.last_sheet_at)}</td>
          <td>{formatNumber(item.statistics_matches)}</td>
          <td>{item.minutes === null ? unknown : formatNumber(item.minutes)}</td>
        </tr>
      ))}
    </Table>
  );
}

/** Who plays for the team now; the filters of the screen do not apply. */
export function Squad({ id }: { id: number }) {
  const squad = useTeamSquad(id);
  const heading = useId();
  // The summary of the team already says that it does not exist.
  if (!squad.data && squad.error instanceof ApiError && squad.error.status === 404) return null;
  return (
    <Loaded query={squad} name="plantilla del equipo">
      {(data) => {
        const title = `Plantilla actual de ${data.team.name}`;
        return (
          <section aria-labelledby={heading}>
            <h2 id={heading}>{title}</h2>
            <p className="meta">
              Temporada {seasonLabel(data.season)}, sin aplicar los filtros. Jugadores cuya planilla
              más reciente es de este equipo: un fichaje aparece con su primera planilla y quien no ha
              sido convocado no aparece. Los minutos suman los conocidos, de fuentes que no siempre
              coinciden.
            </p>
            {data.items.length === 0 ? (
              <Empty>Sin planillas de esta temporada en las competiciones cargadas.</Empty>
            ) : (
              <Players label={title} items={data.items} />
            )}
            <Provenance source={data.source} asOf={data.as_of} freshness={data.freshness} />
          </section>
        );
      }}
    </Loaded>
  );
}
