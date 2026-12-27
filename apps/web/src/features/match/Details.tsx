import { useId, type ReactNode } from 'react';
import { Link } from 'react-router';
import { Empty, Loaded, NotCollected, Provenance } from '../../components/states';
import type { Schemas } from '../../lib/api';
import { formatNumber } from '../../lib/format';
import { eventLabel, injuryLabel, STATISTICS } from './labels';
import { useEvents, useInjuries, useStatistics } from './queries';

type Fixture = Schemas['FixtureDetail'];
type Props = { id: number; fixture: Fixture };
type Rows<Item> = {
  availability: Schemas['Availability'];
  items: Item[] | null;
  source: string[];
  freshness: Schemas['Freshness'];
};

/** One section of stored detail: never collected, empty and with rows read apart. */
function Stored<Item>(props: {
  title: string;
  name: string;
  query: { data: Rows<Item> | undefined; error: unknown; refetch: () => unknown };
  missing: string;
  empty: string;
  note?: string;
  children: (items: Item[]) => ReactNode;
}) {
  const heading = useId();
  return (
    <section aria-labelledby={heading}>
      <h2 id={heading}>{props.title}</h2>
      {props.note && <p className="meta">{props.note}</p>}
      <Loaded query={props.query} name={props.name}>
        {(data) => (
          <>
            {data.availability === 'not_collected' || !data.items ? (
              <p className="state">
                <NotCollected />: {props.missing}
              </p>
            ) : data.items.length === 0 ? (
              <Empty>{props.empty}</Empty>
            ) : (
              props.children(data.items)
            )}
            <Provenance
              source={data.source}
              asOf={data.freshness.observed_at}
              freshness={data.freshness}
            />
          </>
        )}
      </Loaded>
    </section>
  );
}

function Table(props: { label: string; heads: string[]; children: ReactNode }) {
  return (
    <div className="scroll">
      <table className="detail" aria-label={props.label}>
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

function PlayerName({ player }: { player: Schemas['Ref'] }) {
  return (
    <Link className="inline" to={`/players?player=${player.id}`}>
      {player.name}
    </Link>
  );
}

export function Injuries({ id }: Props) {
  return (
    <Stored
      title="Lesiones y dudas"
      name="lesiones"
      query={useInjuries(id)}
      note="Es lo que el proveedor informa hoy sobre este partido; no se sabe si se conocía antes del partido."
      missing="no se guardaron reportes de lesiones de esta temporada. No dice nada sobre el partido."
      empty="El reporte de la temporada no incluye este partido; no significa que no hubiera lesionados."
    >
      {(items) => (
        <Table label="Lesiones y dudas" heads={['Equipo', 'Jugador', 'Estado', 'Motivo informado']}>
          {items.map((item, index) => (
            <tr key={index}>
              <td>{item.team.name}</td>
              <td>
                <PlayerName player={item.player} />
              </td>
              <td>{injuryLabel(item.report_kind)}</td>
              <td>{item.reason}</td>
            </tr>
          ))}
        </Table>
      )}
    </Stored>
  );
}

function Players({ event }: { event: Schemas['Event'] }) {
  const { player, related_player: related, related_role: role } = event;
  // In a substitution the related player comes on and the other one goes off.
  if (role === 'player_in') {
    return (
      <>
        {related && (
          <span className="line">
            Entra: <PlayerName player={related} />
          </span>
        )}
        {player && (
          <span className="line">
            Sale: <PlayerName player={player} />
          </span>
        )}
      </>
    );
  }
  return (
    <>
      {player && (
        <span className="line">
          <PlayerName player={player} />
        </span>
      )}
      {related && (
        <span className="line meta">
          Asistencia: <PlayerName player={related} />
        </span>
      )}
    </>
  );
}

export function Events({ id }: Props) {
  return (
    <Stored
      title="Eventos"
      name="eventos"
      query={useEvents(id)}
      missing="no se guardaron los eventos de este partido."
      empty="Recopilado, sin eventos para este partido."
    >
      {(items) => (
        <Table label="Eventos" heads={['Minuto', 'Equipo', 'Evento', 'Jugadores']}>
          {items.map((event) => (
            <tr key={event.sequence}>
              <td>
                {event.elapsed}
                {event.extra !== null && `+${event.extra}`}′
              </td>
              <td>{event.team.name}</td>
              <td>{eventLabel(event.type, event.detail)}</td>
              <td>
                <Players event={event} />
              </td>
            </tr>
          ))}
        </Table>
      )}
    </Stored>
  );
}

function amount(found: Schemas['Statistic'] | undefined): ReactNode {
  if (found?.value == null) return <span className="missing">Sin dato</span>;
  const { value, unit } = found;
  const digits = unit === 'goals' ? 2 : Number.isInteger(value) ? 0 : 1;
  return `${formatNumber(value, digits)}${unit === 'percent' ? ' %' : ''}`;
}

function Comparison({ fixture, items }: { fixture: Fixture; items: Schemas['Statistic'][] }) {
  const known = Object.keys(STATISTICS);
  const order = (code: string) => (known.indexOf(code) + 1 || known.length + 1);
  const codes = [...new Set(items.map((item) => item.code))].sort((a, b) => order(a) - order(b));
  const sides = [fixture.home, fixture.away];
  const of = (team: Schemas['Ref'], code: string) =>
    items.find((item) => item.team.id === team.id && item.code === code);
  const covered = sides.map(
    (team) =>
      `${team.name} en ${codes.filter((code) => of(team, code)?.value != null).length} de ${codes.length}`,
  );
  return (
    <>
      <Table label="Estadísticas por equipo" heads={['Estadística', ...sides.map((side) => side.name)]}>
        {codes.map((code) => (
          <tr key={code}>
            <th scope="row">{STATISTICS[code] ?? code}</th>
            {sides.map((team) => (
              <td key={team.id}>{amount(of(team, code))}</td>
            ))}
          </tr>
        ))}
      </Table>
      <p className="meta">
        Con dato: {covered[0]} estadísticas; {covered[1]}.
      </p>
    </>
  );
}

export function Statistics({ id, fixture }: Props) {
  return (
    <Stored
      title="Estadísticas"
      name="estadísticas"
      query={useStatistics(id)}
      missing="no se guardaron las estadísticas de este partido."
      empty="Recopilado, sin estadísticas para este partido."
    >
      {(items) => <Comparison fixture={fixture} items={items} />}
    </Stored>
  );
}
